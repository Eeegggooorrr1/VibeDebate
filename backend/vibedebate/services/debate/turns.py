from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.debates.dto import ChatSeed
from vibedebate.ai.debates.interfaces import DebateIntelligence
from vibedebate.ai.generation.budget import ContextBudgetPolicy
from vibedebate.ai.opponent.dto import OpponentChunk
from vibedebate.ai.opponent.service import OpponentReplyService
from vibedebate.ai.personas.service import PersonaRegistry
from vibedebate.ai.prompts.references import ReplyReferenceRenderer
from vibedebate.ai.providers.dto import AIMessage, AISource, AIStreamOptions
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.services.usage import UsageQuota
from vibedebate.core.db import transaction
from vibedebate.core.exceptions import AppError
from vibedebate.models.debate import Debate, DebateChat
from vibedebate.models.enums import ChatSide
from vibedebate.repositories.debates.analysis import AnalysisRepository
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.repositories.debates.turn_context import TurnContextRepositoryFactory
from vibedebate.schemas.internal.analysis import AnalysisContext
from vibedebate.schemas.internal.debate import PreparedTurn
from vibedebate.schemas.internal.progression import ProgressState
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.requests.debate import MessageCreate
from vibedebate.schemas.responses.debate import MessageResponse
from vibedebate.services.debate.analysis import AnalysisService
from vibedebate.services.debate.compression import ContextCompressionService
from vibedebate.services.debate.exceptions import ChatInactiveError
from vibedebate.services.debate.progression import ChatProgressPolicy
from vibedebate.services.debate.web_search import DebateWebSearch

logger = logging.getLogger(__name__)


from vibedebate.services.debate.shared import (
    build_debate_prompt_context,
    resolve_active_user_id,
)


@dataclass
class DebateTurnService:
    factory: async_sessionmaker[AsyncSession]
    intelligence: DebateIntelligence
    compression: ContextCompressionService
    references: ReplyReferenceRenderer
    opponent: OpponentReplyService
    personas: PersonaRegistry
    context_budget: ContextBudgetPolicy
    usage: AIUsageContext
    analyses: AnalysisService
    progression: ChatProgressPolicy
    context_repositories: TurnContextRepositoryFactory
    quota: UsageQuota
    web_search: DebateWebSearch

    async def reserve_and_prepare_turn(
        self,
        current: CurrentUser,
        chat_id: UUID,
        request: MessageCreate,
        key: str,
    ) -> PreparedTurn:
        self.context_budget.ensure_prompt_fits_context(
            [AIMessage(role="user", content=request.content)]
        )
        async with transaction(self.factory) as session:
            repo = DebateRepository(session)
            chat = await repo.get_owned_chat(
                chat_id, await resolve_active_user_id(session, current), lock=True
            )

            debate = await repo.get_owned_debate(chat.debate_id, chat.user_id)

            if debate.status != "active" or chat.status not in (
                "new",
                "active",
                "mastery_suggested",
            ):
                raise ChatInactiveError()

            user, response, replay = await repo.reserve_turn_messages(
                chat, request.content, key, request.reply_to_message_id
            )

            snapshot = PreparedTurn(
                user=MessageResponse.model_validate(user),
                response=MessageResponse.model_validate(response),
                replay=replay,
                user_id=chat.user_id,
                debate_id=debate.id,
            )

            if replay:
                return snapshot

            if request.model is not None or request.web_search:
                snapshot.stream_options = AIStreamOptions(
                    model=request.model or "deepseek-flash", web_search=request.web_search
                )
            await self.quota.require(UsageRepository(session), chat.user_id)
            await AnalysisRepository(session).insert_pending_analysis(user.id)

            snapshot = await self._build_turn_prompt_and_analysis_context(
                repo, chat, debate, snapshot, request
            )

        try:
            count = len(snapshot.history)
            prefix = snapshot.messages[:-count]
            compressed = await self.compression.prepare_compressed_context(
                chat_id,
                snapshot.user_id,
                snapshot.debate_id,
                snapshot.history,
                prefix,
                snapshot.context,
                state=snapshot.summary_state,
            )
            snapshot.messages = prefix + compressed.messages
            self.context_budget.ensure_prompt_fits_context(snapshot.messages)
            analysis = snapshot.analysis_context
            snapshot.analysis_context = AnalysisContext(
                await self.analyses.grounding.attach_analysis_evidence(
                    analysis.messages[:-count]
                    + self.compression.builder.build_unsummarized_messages(
                        snapshot.history, compressed.state
                    ),
                    chat_id,
                    compressed.state,
                    snapshot.user.content,
                ),
                analysis.user_id,
                analysis.debate_id,
                analysis.chat_id,
            )
            return snapshot
        except BaseException:
            await asyncio.shield(self.persist_opponent_reply(snapshot, "", True))
            raise

    async def persist_opponent_reply(
        self,
        snapshot: PreparedTurn,
        text: str,
        failed: bool,
        seed: ChatSeed | None = None,
        user_victory: bool = False,
        sources: list[AISource] | None = None,
    ) -> MessageResponse:
        async with transaction(self.factory) as session:
            repo = DebateRepository(session)
            # Match the chat-first lock order of analysis/progression updates.
            chat = await repo.lock_message_chat(snapshot.response.id)
            result = await repo.save_generated_reply(
                snapshot.response.id, text, failed=failed, sources=sources
            )

            if user_victory and not failed and chat.status != "archived":
                state = self.progression.concede(
                    ProgressState(
                        chat.scored_answers,
                        chat.score_total,
                        chat.good_streak,
                        chat.mastered_at is not None,
                    )
                )
                repo.save_progress(
                    chat,
                    state,
                    self.progression.percentage(state),
                    chat.progress_sequence,
                    source="opponent_concession",
                )

            if seed is not None:
                chat.title, chat.description, chat.seed_claim = (
                    seed.title,
                    seed.description,
                    seed.seed_claim,
                )

            return result

    async def _generate_first_attack_seed(
        self,
        snapshot: PreparedTurn,
    ) -> ChatSeed | None:
        if not snapshot.first_attack:
            return None

        with self.usage.scope(
            snapshot.user_id,
            "attack_seed",
            debate_id=snapshot.debate_id,
            chat_id=snapshot.user.chat_id,
            message_id=snapshot.user.id,
        ):
            seed, _ = await self.intelligence.generate_chat_seed(snapshot.context)

        snapshot.messages[0] = self.opponent.build_reply_instruction(
            snapshot.context | {"seed_claim": seed.seed_claim}
        )
        self.context_budget.ensure_prompt_fits_context(snapshot.messages)

        return seed

    async def stream_opponent_reply(
        self,
        snapshot: PreparedTurn,
    ) -> AsyncIterator[str]:
        if snapshot.replay:
            yield self._format_turn_started_event(snapshot)
            yield self._format_sse_event(
                "message_status", snapshot.response.model_dump(mode="json")
            )

            return

        self.analyses.schedule_message_analysis(
            snapshot.user.id, snapshot.analysis_context
        )
        text, completed, persisted = "", False, False
        user_victory = False
        seed = None
        sources = []
        searching = False

        try:
            yield self._format_turn_started_event(snapshot)
            seed = await self._generate_first_attack_seed(snapshot)
            if await self.web_search.needs_separate_research(snapshot, seed):
                searching = True
                yield self._format_sse_event("web_search_started", {})
                sources = await self.web_search.attach_evidence(snapshot, seed)

            async for chunk in self._stream_metered_reply_chunks(snapshot):
                if chunk.searching and not searching:
                    searching = True
                    yield self._format_sse_event("web_search_started", {})

                if chunk.delta:
                    text += chunk.delta
                    yield self._format_sse_event("delta", {"content": chunk.delta})

                if chunk.finished:
                    completed = True
                    user_victory = chunk.user_victory
                    sources = chunk.sources or sources

            if not completed or not text.strip():
                raise AIInvalidResponseError("Incomplete AI response")

            response = await self.persist_opponent_reply(
                snapshot, text, False, seed, user_victory=user_victory, sources=sources
            )

            persisted = True
            yield self._format_sse_event(
                "message_completed", response.model_dump(mode="json")
            )
        except Exception as exc:
            await self.persist_opponent_reply(snapshot, text, True, seed)

            persisted = True
            yield self._format_turn_error_event(snapshot, exc)
        finally:
            if not persisted:
                await asyncio.shield(
                    self.persist_opponent_reply(snapshot, text, True, seed)
                )

    async def _build_turn_prompt_and_analysis_context(
        self,
        repo: DebateRepository,
        chat: DebateChat,
        debate: Debate,
        snapshot: PreparedTurn,
        request: MessageCreate,
    ) -> PreparedTurn:
        contexts = self.context_repositories.for_debate_repository(repo)
        persona = await contexts.get_opponent_configuration(
            chat.opponent_persona_id, chat.difficulty
        )

        context = build_debate_prompt_context(debate) | {
            "side": chat.side,
            "seed_claim": chat.seed_claim,
            "difficulty": chat.difficulty,
            "persona": self.personas.build_persona_prompt_context(
                persona.base_prompt_config
            ),
            "victory_marker": self.opponent.generate_victory_marker(),
        }
        if snapshot.stream_options and snapshot.stream_options.web_search:
            context["web_search_date"] = datetime.now(UTC).date().isoformat()

        state = await self.compression.repository.load(repo.session, chat.id)
        after = (
            state.covered_through_sequence_no
            if state and state.covered_through_sequence_no < snapshot.user.sequence_no
            else 0
        )
        snapshot.summary_state = state if after else None
        history = await contexts.list_completed_history(
            chat.id, snapshot.user.sequence_no - 1, after
        )

        history.append(snapshot.user)
        snapshot.analysis_context = AnalysisContext(
            self.analyses.build_analysis_prompt_messages(
                snapshot.user, chat, debate, history
            ),
            chat.user_id,
            chat.debate_id,
            chat.id,
        )

        messages = [self.opponent.build_reply_instruction(context)]
        messages.extend(
            self.references.build_reply_reference_messages(
                snapshot.user.reply_to_message_id, snapshot.user.reply_to_content
            )
        )
        messages.extend(
            AIMessage(role=m.role, content=m.content)
            for m in history
            if m.id != snapshot.response.id and m.generation_status == "completed"
        )
        snapshot.history = history
        snapshot.messages = messages
        snapshot.first_attack = (
            chat.side == ChatSide.ATTACK
            and not chat.attack_hint
            and not any(
                m.role == "assistant" and m.generation_status == "completed"
                for m in history
            )
        )
        if snapshot.first_attack and after:
            snapshot.first_attack = not await repo.has_completed_assistant(
                chat.id, snapshot.user.sequence_no - 1
            )
        snapshot.context = context | {"first_argument": request.content}

        return snapshot

    @staticmethod
    def _format_sse_event(
        name: str,
        payload: dict,
    ) -> str:
        return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    def _format_turn_started_event(
        self,
        snapshot: PreparedTurn,
    ) -> str:
        return self._format_sse_event(
            "message_started",
            {
                "user_message": snapshot.user.model_dump(mode="json"),
                "response": snapshot.response.model_dump(mode="json"),
                "replayed": snapshot.replay,
            },
        )

    def _format_turn_error_event(
        self,
        snapshot: PreparedTurn,
        error: Exception,
    ) -> str:
        if not isinstance(error, AppError):
            logger.exception("Debate generation failed")

        return self._format_sse_event(
            "error",
            {
                "code": (
                    error.code if isinstance(error, AppError) else "generation_failed"
                ),
                "message": "Response generation failed",
                "message_id": str(snapshot.response.id),
            },
        )

    async def _stream_metered_reply_chunks(
        self,
        snapshot: PreparedTurn,
    ) -> AsyncIterator[OpponentChunk]:
        with self.usage.scope(
            snapshot.user_id,
            "opponent_reply",
            debate_id=snapshot.debate_id,
            chat_id=snapshot.user.chat_id,
            message_id=snapshot.response.id,
        ):
            arguments = (snapshot.messages, snapshot.context.get("victory_marker"))
            stream = (
                self.opponent.stream_reply(*arguments, options=snapshot.stream_options)
                if snapshot.stream_options else self.opponent.stream_reply(*arguments)
            )
            async for chunk in stream:
                yield chunk
