from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.analysis.dto import AnalysisResult
from vibedebate.ai.analysis.interfaces import MessageAnalyzer
from vibedebate.ai.prompts.references import ReplyReferenceRenderer
from vibedebate.ai.providers.dto import AIMessage
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.core.db import transaction
from vibedebate.models.analysis import MessageAnalysis, AnalysisIssue
from vibedebate.repositories.analysis import AnalysisRepository
from vibedebate.repositories.chat_reads import ChatReadRepository, analysis_response
from vibedebate.repositories.debate import DebateRepository
from vibedebate.schemas.internal.analysis import AnalysisContext
from vibedebate.services.debate.analysis_grounding import AnalysisGroundingService
from vibedebate.services.debate.compression import ContextCompressionService
from vibedebate.services.debate.exceptions import MessageNotAnalyzableError
from vibedebate.services.debate.progression import ChatProgressPolicy, ProgressState

logger = logging.getLogger(__name__)


class AnalysisService:
    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        analyzer: MessageAnalyzer,
        progression: ChatProgressPolicy,
        reads: ChatReadRepository,
        usage: AIUsageContext,
        references: ReplyReferenceRenderer,
        compression: ContextCompressionService,
        grounding: AnalysisGroundingService,
    ):
        self.factory, self.analyzer = factory, analyzer
        self.progression, self.reads = progression, reads
        self.usage = usage
        self.references = references
        self.compression = compression
        self.grounding = grounding
        self.tasks: dict[UUID, asyncio.Task] = {}
        self.recovery_task: asyncio.Task | None = None

    def start(
        self,
        message_id: UUID,
        context: AnalysisContext | None = None,
    ):
        if message_id not in self.tasks:
            task = asyncio.create_task(self._run(message_id, context))
            self.tasks[message_id] = task
            task.add_done_callback(lambda _: self.tasks.pop(message_id, None))

    async def close(
        self,
    ):
        tasks = list(self.tasks.values())
        if self.recovery_task:
            tasks.append(self.recovery_task)

        for task in tasks:
            task.cancel()

        await asyncio.gather(*tasks, return_exceptions=True)

    async def get(
        self,
        user_id: UUID,
        message_id: UUID,
        *,
        retry: bool = False,
    ):
        if not retry:
            result = await self.reads.analysis(user_id, message_id)
            if result.status == "pending":
                self.start(message_id)
            return result.model_dump(mode="json")

        async with transaction(self.factory) as session:
            debates = DebateRepository(session)
            analyses = AnalysisRepository(session)
            message = await debates.message(message_id, user_id=user_id)

            if message.role != "user" or message.generation_status != "completed":
                raise MessageNotAnalyzableError()

            await debates.chat(message.chat_id, user_id, lock=True)
            analysis = await analyses.get_or_create(message_id)

            self._reset_analysis(analysis, retry)
            issues = await analyses.issues(analysis.id)

            result = self._analysis_response(message_id, analysis, issues)

        if result["status"] == "pending":
            self.start(message_id)

        return result

    async def recover(self) -> None:
        while True:
            try:
                async with transaction(self.factory) as session:
                    await AnalysisRepository(session).recover_stale()
            except Exception:
                logger.warning("Analysis recovery failed", exc_info=True)
            await asyncio.sleep(60)

    async def _run(
        self,
        message_id: UUID,
        context: AnalysisContext | None = None,
    ) -> None:
        analysis_id = None

        try:
            async with transaction(self.factory) as session:
                analysis_id = await AnalysisRepository(session).claim(message_id)

                if analysis_id is None:
                    return

            if context is None:
                context = await self._analysis_context(message_id)
            messages, owner, debate_id, chat_id = context

            with self.usage.scope(
                owner,
                "message_analysis",
                debate_id=debate_id,
                chat_id=chat_id,
                message_id=message_id,
            ):
                result = await self.analyzer.analyze(messages)

            await self._save_analysis(analysis_id, message_id, result)
        except (Exception, asyncio.CancelledError) as exc:
            if not isinstance(exc, asyncio.CancelledError):
                logger.warning("Message analysis failed: %s", type(exc).__name__)

            if analysis_id:
                await asyncio.shield(self._failed(analysis_id))

    async def _failed(
        self,
        analysis_id: UUID,
    ) -> None:
        async with transaction(self.factory) as session:
            await AnalysisRepository(session).fail(analysis_id)

    @staticmethod
    def _analysis_response(
        message_id: UUID,
        analysis: MessageAnalysis,
        issues: list[AnalysisIssue],
    ) -> dict:
        return analysis_response(message_id, analysis, issues).model_dump(mode="json")

    @staticmethod
    def _reset_analysis(
        analysis: MessageAnalysis,
        retry: bool,
    ) -> None:
        if (
            analysis.analysis_status == "running"
            and analysis.started_at
            and analysis.started_at < datetime.now(timezone.utc) - timedelta(minutes=10)
        ):
            analysis.analysis_status = "failed"

        if retry and analysis.analysis_status == "failed":
            analysis.analysis_status, analysis.completed_at = "pending", None

    async def _analysis_context(
        self,
        message_id: UUID,
    ) -> AnalysisContext:
        async with self.factory() as connection:
            repo = DebateRepository(connection)
            message, chat, debate = await repo.message_context(message_id)
            state = await self.compression.repository.load(connection, chat.id)
            after = (
                state.covered_through_sequence_no
                if state and state.covered_through_sequence_no < message.sequence_no
                else 0
            )
            history = await repo.completed_history(chat.id, message.sequence_no, after)
        messages = self.context_messages(message, chat, debate, history)
        prefix = messages[: -len(history)]
        compact = await self.compression.prepare(
            chat.id,
            chat.user_id,
            chat.debate_id,
            history,
            prefix,
            {"topic": debate.topic_title, "side": chat.side},
            state=state if after else None,
        )
        messages = await self.grounding.enrich(
            prefix + self.compression.builder.tail(history, compact.state),
            chat.id,
            compact.state,
            message.content,
        )

        return AnalysisContext(
            messages,
            chat.user_id,
            chat.debate_id,
            chat.id,
        )

    def context_messages(self, message, chat, debate, history) -> list[AIMessage]:
        return (
            [
                AIMessage(
                    role="system",
                    content=(
                        f"Тема: {debate.topic_title}\nОбщая позиция пользователя в дебатах (не обязательно его текущий тезис): {debate.user_position}\n"
                        f"Направление: {chat.side}\nТезис оппонента в Defense: {chat.seed_claim if chat.side == 'defense' else 'нет'}"
                    ),
                )
            ]
            + self.references.messages(
                message.reply_to_message_id, message.reply_to_content
            )
            + [AIMessage(role=m.role, content=m.content) for m in history]
        )

    async def _save_analysis(
        self,
        analysis_id: UUID,
        message_id: UUID,
        result: AnalysisResult,
    ) -> None:
        async with transaction(self.factory) as session:
            chat = await AnalysisRepository(session).complete(
                analysis_id,
                message_id,
                values={
                    "is_substantive": result.is_substantive,
                    "overall_score": result.overall_score,
                    "confidence": result.confidence,
                    "dimensions": {d.key: d.model_dump() for d in result.dimensions},
                    "strengths": result.strengths,
                    "conduct_flags": result.conduct_flags,
                    "next_step": result.next_step,
                },
                issues=[
                    {"issue_type": issue.type, **issue.model_dump(exclude={"type"})}
                    for issue in result.issues
                ],
            )

            if chat is None:
                return

            repo = DebateRepository(session)
            state = ProgressState(
                chat.scored_answers,
                chat.score_total,
                chat.good_streak,
                chat.mastered_at is not None,
            )

            while True:
                rows = await repo.progress_batch(chat)
                sequence = chat.progress_sequence

                for seq, status, substantive, score, critical in rows:
                    if status != "completed":
                        break
                    state = self.progression.advance(
                        state,
                        float(score) if substantive and score is not None else None,
                        critical,
                    )
                    sequence = seq

                repo.save_progress(
                    chat, state, self.progression.percentage(state), sequence
                )

                if len(rows) < 64 or sequence != rows[-1][0]:
                    break
