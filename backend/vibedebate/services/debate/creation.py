from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.debates.dto import DebatePlan, ChatSeed
from vibedebate.ai.debates.interfaces import DebateIntelligence
from vibedebate.ai.personas.service import PersonaRegistry
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.services.usage import UsageQuota
from vibedebate.core.db import transaction
from vibedebate.models.debate import Debate, DebateChat, ChatMessage
from vibedebate.models.enums import ChatSide
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.requests.debate import (
    AdvancedDebateCreate,
    BasicDebateCreate,
    ChatCreate,
    SuggestionRequest,
)
from vibedebate.schemas.responses.debate import (
    DebateResponse,
    DebateDetail,
    ChatResponse,
)
from vibedebate.services.debate.exceptions import DebateInactiveError


from vibedebate.services.debate.shared import (
    build_debate_prompt_context,
    resolve_active_user_id,
)


@dataclass
class DebateCreationService:
    factory: async_sessionmaker[AsyncSession]
    intelligence: DebateIntelligence
    personas: PersonaRegistry
    usage: AIUsageContext
    quota: UsageQuota

    async def create_advanced_debate(
        self,
        current: CurrentUser,
        request: AdvancedDebateCreate,
    ) -> DebateDetail:
        return await self._create_debate(current, request)

    async def create_basic_debate(
        self,
        current: CurrentUser,
        request: BasicDebateCreate,
        difficulty: int,
    ) -> DebateDetail:
        return await self._create_debate(
            current,
            AdvancedDebateCreate(
                topic_id=request.topic_id,
                user_position=request.user_position,
                difficulty=difficulty,
            ),
            mode="basic",
            chosen_title=request.topic_title,
            fixed_opponent_position=request.opponent_position,
        )

    async def _create_debate(
        self,
        current: CurrentUser,
        request: AdvancedDebateCreate,
        *,
        mode: str = "advanced",
        chosen_title: str | None = None,
        fixed_opponent_position: str | None = None,
    ) -> DebateDetail:
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

            repo = DebateRepository(session)
            topic = (
                await repo.get_active_topic(
                    request.topic_id, basic_only=mode == "basic"
                )
                if request.topic_id
                else None
            )

            title = chosen_title or (topic.title if topic else request.custom_topic)
            description = topic.description if topic and title == topic.title else ""
            persona = await repo.get_available_opponent(
                request.opponent_persona_id, request.difficulty
            )

            persona_id = persona.id
            await self.quota.require(UsageRepository(session), user_id)

        with self.usage.scope(user_id, "debate_plan"):
            context = {
                "topic": title,
                "description": description,
                "user_position": request.user_position,
                "persona": self.personas.build_persona_prompt_context(
                    persona.base_prompt_config
                ),
                "difficulty": request.difficulty,
            }
            if fixed_opponent_position is not None:
                context["fixed_opponent_position"] = fixed_opponent_position
            plan, _ = await self.intelligence.generate_debate_plan(context)
            if fixed_opponent_position is not None:
                plan = plan.model_copy(
                    update={"opponent_position": fixed_opponent_position}
                )
            await self.intelligence.check_content(
                {
                    "topic": title,
                    "user_position": request.user_position,
                    "generated_plan": plan.model_dump(),
                }
            )

        async with transaction(self.factory) as session:
            repo = DebateRepository(session)

            return await self._save_debate(
                repo,
                request,
                user_id,
                persona_id,
                title,
                plan,
                mode=mode,
            )

    async def create_chat(
        self,
        current: CurrentUser,
        debate_id: UUID,
        request: ChatCreate,
    ) -> ChatResponse:
        async with transaction(self.factory) as session:
            repo = DebateRepository(session)
            debate = await repo.get_owned_debate(
                debate_id, await resolve_active_user_id(session, current)
            )

            if debate.status != "active":
                raise DebateInactiveError()

            request = await self._apply_basic_debate_chat_settings(
                repo, debate, request
            )
            persona = await repo.get_available_opponent(
                request.opponent_persona_id, request.difficulty
            )

            persona_id = persona.id
            await self.quota.require(UsageRepository(session), debate.user_id)
            context = build_debate_prompt_context(debate) | {
                "title": request.title,
                "description": request.description,
                "side": request.side,
                "persona": self.personas.build_persona_prompt_context(
                    persona.base_prompt_config
                ),
                "difficulty": request.difficulty,
                "existing_topics": [
                    {"title": c.title, "seed_claim": c.seed_claim}
                    for c in await repo.list_debate_chats(debate.id)
                ],
            }

        seed = await self._resolve_new_chat_seed(request, debate, context)
        candidate = request.accepted_suggestion
        payload = candidate.model_dump() if candidate is not None else None
        with self.usage.scope(debate.user_id, "content_check", debate_id=debate.id):
            await self.intelligence.check_content(
                context | {"generated_seed": payload or seed.model_dump()}
            )
        if payload or (
            request.side == ChatSide.ATTACK and (request.title or request.description)
        ):
            with self.usage.scope(
                debate.user_id, "chat_topic_check", debate_id=debate.id
            ):
                await self.intelligence.check_subtopic(
                    build_debate_prompt_context(debate)
                    | {
                        "side": request.side,
                        "title": request.title,
                        "description": request.description,
                        "candidate": payload,
                    }
                )

        async with transaction(self.factory) as session:
            repo = DebateRepository(session)

            return await self._save_chat(
                repo, debate_id, debate.user_id, persona_id, request, seed
            )

    async def suggest_chat_subtopic(
        self,
        current: CurrentUser,
        debate_id: UUID,
        request: SuggestionRequest,
    ):
        async with transaction(self.factory) as session:
            repo = DebateRepository(session)
            debate = await repo.get_owned_debate(
                debate_id, await resolve_active_user_id(session, current)
            )

            if debate.status != "active":
                raise DebateInactiveError()

            await self.quota.require(UsageRepository(session), debate.user_id)
            request = await self._apply_basic_debate_chat_settings(
                repo, debate, request
            )
            persona = await repo.get_available_opponent(
                request.opponent_persona_id, request.difficulty
            )

            context = build_debate_prompt_context(debate) | {
                "side": request.side,
                "direction": request.title,
                "persona": self.personas.build_persona_prompt_context(
                    persona.base_prompt_config
                ),
                "difficulty": request.difficulty,
                "existing_topics": [
                    c.title for c in await repo.list_debate_chats(debate_id)
                ],
                "previous_titles": request.previous_titles,
            }

        with self.usage.scope(debate.user_id, "chat_suggestion", debate_id=debate_id):
            suggestion, _ = await self.intelligence.generate_chat_subtopic(context)

        return suggestion

    @staticmethod
    async def _apply_basic_debate_chat_settings[Request: (
        ChatCreate,
        SuggestionRequest,
    )](repo: DebateRepository, debate: Debate, request: Request,) -> Request:
        if debate.mode != "basic":
            return request
        difficulty = await repo.opening_difficulty(debate.id)
        if difficulty is None:
            difficulty = min(await repo.basic_difficulties())
        return request.model_copy(
            update={"opponent_persona_id": None, "difficulty": difficulty}
        )

    async def _resolve_new_chat_seed(
        self,
        request: ChatCreate,
        debate: Debate,
        context: dict[str, Any],
    ) -> ChatSeed:
        if request.accepted_suggestion:
            seed = ChatSeed(**request.accepted_suggestion.model_dump(exclude={"hint"}))
        elif request.side == ChatSide.DEFENSE:
            with self.usage.scope(
                debate.user_id, "chat_topic_check", debate_id=debate.id
            ):
                await self.intelligence.check_subtopic(
                    build_debate_prompt_context(debate)
                    | {
                        "side": request.side,
                        "title": request.title,
                        "description": request.description,
                        "candidate": None,
                    }
                )
            with self.usage.scope(debate.user_id, "defense_seed", debate_id=debate.id):
                seed, _ = await self.intelligence.generate_chat_seed(context)
        else:
            seed = ChatSeed(
                title=request.title or "Новая атака",
                description=request.description or "Аргумент пользователя",
                seed_claim="Начните с аргумента",
            )

        return seed

    async def _save_debate(
        self,
        repo: DebateRepository,
        request: AdvancedDebateCreate,
        user_id: UUID,
        persona_id: UUID,
        title: str,
        plan: DebatePlan,
        *,
        mode: str,
    ) -> DebateDetail:
        if request.topic_id:
            await repo.get_active_topic(request.topic_id, basic_only=mode == "basic")

        await repo.get_available_opponent(persona_id, request.difficulty)

        debate = await repo.insert_entity(
            Debate(
                user_id=user_id,
                mode=mode,
                topic_id=request.topic_id,
                custom_topic=request.custom_topic,
                topic_title=title,
                user_position=request.user_position,
                opponent_position=plan.opponent_position,
            )
        )

        chats = [
            ChatResponse.model_validate(
                await self._insert_chat_with_opening_message(
                    repo, debate, seed, persona_id, request.difficulty, ChatSide.DEFENSE
                )
            )
            for seed in plan.chats
        ]

        return DebateDetail(
            **DebateResponse.model_validate(debate).model_dump(), chats=chats
        )

    async def _save_chat(
        self,
        repo: DebateRepository,
        debate_id: UUID,
        user_id: UUID,
        persona_id: UUID,
        request: ChatCreate,
        seed: ChatSeed,
    ) -> ChatResponse:
        debate = await repo.get_owned_debate(debate_id, user_id)

        if debate.status != "active":
            raise DebateInactiveError()

        await repo.get_available_opponent(persona_id, request.difficulty)

        chat = await self._insert_chat_with_opening_message(
            repo,
            debate,
            seed,
            persona_id,
            request.difficulty,
            request.side,
            attack_hint=(
                request.accepted_suggestion.hint
                if request.accepted_suggestion and request.side == ChatSide.ATTACK
                else None
            ),
        )

        return ChatResponse.model_validate(chat)

    async def _insert_chat_with_opening_message(
        self,
        repo: DebateRepository,
        debate: Debate,
        seed: ChatSeed,
        persona_id: UUID,
        difficulty: int,
        side: str,
        attack_hint: str | None = None,
    ) -> DebateChat:
        chat = await repo.insert_entity(
            DebateChat(
                debate_id=debate.id,
                user_id=debate.user_id,
                side=side,
                attack_hint=attack_hint,
                user_role="attacker" if side == ChatSide.ATTACK else "defender",
                opponent_persona_id=persona_id,
                difficulty=difficulty,
                status="new",
                **seed.model_dump(),
            )
        )

        if side == ChatSide.DEFENSE:
            await repo.insert_entity(
                ChatMessage(
                    chat_id=chat.id,
                    sequence_no=1,
                    role="assistant",
                    content=seed.seed_claim,
                    generation_status="completed",
                    completed_at=datetime.now(timezone.utc),
                )
            )

        return chat
