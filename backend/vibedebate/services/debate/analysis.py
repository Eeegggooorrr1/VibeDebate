from __future__ import annotations

import asyncio
import logging
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.analysis.dto import AnalysisResult
from vibedebate.ai.analysis.interfaces import MessageAnalyzer
from vibedebate.ai.prompts.references import ReplyReferenceRenderer
from vibedebate.ai.providers.dto import AIMessage
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.core.db import transaction
from vibedebate.core.config.analysis_worker import AnalysisWorkerSettings
from vibedebate.models.analysis import MessageAnalysis, AnalysisIssue
from vibedebate.repositories.debates.analysis import AnalysisRepository
from vibedebate.repositories.debates.reads import ChatReadRepository, analysis_response
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.schemas.internal.analysis import AnalysisContext
from vibedebate.services.debate.analysis_grounding import AnalysisGroundingService
from vibedebate.services.debate.compression import ContextCompressionService
from vibedebate.services.debate.exceptions import MessageNotAnalyzableError
from vibedebate.services.debate.progression import ChatProgressPolicy, ProgressState
from vibedebate.services.usage import UsageQuota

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
        settings: AnalysisWorkerSettings,
        quota: UsageQuota,
    ):
        self.factory, self.analyzer = factory, analyzer
        self.progression, self.reads = progression, reads
        self.usage = usage
        self.references = references
        self.compression = compression
        self.grounding = grounding
        self.settings = settings
        self.quota = quota
        self.tasks: dict[UUID, asyncio.Task] = {}

    def schedule_message_analysis(
        self,
        message_id: UUID,
        context: AnalysisContext | None = None,
    ):
        if message_id not in self.tasks and len(self.tasks) < self.settings.concurrency:
            task = asyncio.create_task(self._process_message_analysis(message_id, context))
            self.tasks[message_id] = task
            task.add_done_callback(lambda _: self.tasks.pop(message_id, None))

    async def close(
        self,
    ):
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()

        await asyncio.gather(*tasks, return_exceptions=True)

    async def get_message_analysis(
        self,
        user_id: UUID,
        message_id: UUID,
        *,
        retry: bool = False,
    ):
        if not retry:
            result = await self.reads.get_message_analysis(user_id, message_id)
            return result.model_dump(mode="json")

        async with transaction(self.factory) as session:
            debates = DebateRepository(session)
            analyses = AnalysisRepository(session)
            message = await debates.get_message(message_id, user_id=user_id)

            if message.role != "user" or message.generation_status != "completed":
                raise MessageNotAnalyzableError()

            await debates.get_owned_chat(message.chat_id, user_id, lock=True)
            analysis = await analyses.lock_message_analysis(message_id)

            if analysis is None:
                await self.quota.require(UsageRepository(session), user_id)
                analysis = await analyses.insert_pending_analysis(message_id)
            elif analysis.analysis_status == "failed":
                await self.quota.require(UsageRepository(session), user_id)
                analysis.analysis_status = "pending"
                analysis.completed_at = None
            issues = await analyses.list_analysis_issues(analysis.id)

            result = self._analysis_response(message_id, analysis, issues)

        if result["status"] == "pending":
            self.schedule_message_analysis(message_id)

        return result

    async def recover_pending_analyses(self) -> None:
        while True:
            try:
                capacity = self.settings.concurrency - len(self.tasks)
                if capacity:
                    async with self.factory() as session:
                        messages = await AnalysisRepository(session).list_recoverable_message_ids(
                            self.settings.pending_grace_seconds,
                            self.settings.concurrency,
                        )
                    for message_id in messages:
                        self.schedule_message_analysis(message_id)
            except Exception:
                logger.warning("Analysis recovery failed", exc_info=True)
            await asyncio.sleep(self.settings.scan_seconds)

    async def _process_message_analysis(
        self,
        message_id: UUID,
        context: AnalysisContext | None = None,
    ) -> None:
        analysis_id = None
        token = uuid4()

        try:
            async with transaction(self.factory) as session:
                analysis_id = await AnalysisRepository(session).claim_pending_analysis(
                    message_id, token, self.settings.lease_seconds
                )

                if analysis_id is None:
                    return

            async with asyncio.TaskGroup() as group:
                finished = asyncio.Event()
                group.create_task(self._renew_analysis_lease(analysis_id, token, finished))
                try:
                    if context is None:
                        context = await self._load_analysis_context(message_id)
                    messages, owner, debate_id, chat_id = context
                    with self.usage.scope(
                        owner,
                        "message_analysis",
                        debate_id=debate_id,
                        chat_id=chat_id,
                        message_id=message_id,
                    ):
                        result = await self.analyzer.evaluate_message(messages)
                    await self._persist_analysis_result(analysis_id, message_id, result, token)
                finally:
                    finished.set()
        except (Exception, asyncio.CancelledError) as exc:
            if not isinstance(exc, asyncio.CancelledError):
                logger.warning("Message analysis failed: %s", type(exc).__name__)

            if analysis_id:
                try:
                    await asyncio.shield(
                        self._stop_analysis_attempt(
                            analysis_id,
                            token,
                            retry=isinstance(exc, asyncio.CancelledError),
                        )
                    )
                except Exception:
                    logger.warning("Could not release analysis lease", exc_info=True)

    async def _renew_analysis_lease(
        self, analysis_id: UUID, token: UUID, finished: asyncio.Event
    ) -> None:
        while not finished.is_set():
            try:
                await asyncio.wait_for(finished.wait(), self.settings.renew_seconds)
                return
            except TimeoutError:
                pass
            async with transaction(self.factory) as session:
                renewed = await AnalysisRepository(session).renew_analysis_lease(
                    analysis_id, token, self.settings.lease_seconds
                )
            if not renewed and not finished.is_set():
                raise RuntimeError("Analysis lease was reassigned")

    async def _stop_analysis_attempt(self, analysis_id: UUID, token: UUID, *, retry: bool) -> None:
        async with transaction(self.factory) as session:
            await AnalysisRepository(session).stop_analysis_attempt(analysis_id, token, retry=retry)

    @staticmethod
    def _analysis_response(
        message_id: UUID,
        analysis: MessageAnalysis,
        issues: list[AnalysisIssue],
    ) -> dict:
        return analysis_response(message_id, analysis, issues).model_dump(mode="json")

    async def _load_analysis_context(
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
        messages = self.build_analysis_prompt_messages(message, chat, debate, history)
        prefix = messages[: -len(history)]
        compact = await self.compression.prepare_compressed_context(
            chat.id,
            chat.user_id,
            chat.debate_id,
            history,
            prefix,
            {"topic": debate.topic_title, "side": chat.side},
            state=state if after else None,
        )
        messages = await self.grounding.attach_analysis_evidence(
            prefix + self.compression.builder.build_unsummarized_messages(history, compact.state),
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

    def build_analysis_prompt_messages(self, message, chat, debate, history) -> list[AIMessage]:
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
            + self.references.build_reply_reference_messages(
                message.reply_to_message_id, message.reply_to_content
            )
            + [AIMessage(role=m.role, content=m.content) for m in history]
        )

    async def _persist_analysis_result(
        self,
        analysis_id: UUID,
        message_id: UUID,
        result: AnalysisResult,
        token: UUID | None = None,
    ) -> None:
        async with transaction(self.factory) as session:
            chat = await AnalysisRepository(session).persist_completed_analysis(
                analysis_id,
                message_id,
                token=token,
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
                rows = await repo.list_progress_inputs(chat)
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
