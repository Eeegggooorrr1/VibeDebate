from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Text, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from vibedebate.repositories.cache.invalidation import invalidate_on_commit

from vibedebate.models.analysis import AnalysisIssue, MessageAnalysis
from vibedebate.models.debate import ChatMessage, Debate, DebateChat
from vibedebate.models.user import User
from vibedebate.schemas.internal.analysis_event import ANALYSIS_EVENT_CHANNEL


@dataclass
class AnalysisRepository:
    session: AsyncSession

    async def insert_pending_analysis(self, message_id: UUID) -> MessageAnalysis:
        analysis = MessageAnalysis(message_id=message_id, analysis_status="pending")
        self.session.add(analysis)
        await self.session.flush()

        return analysis

    async def lock_message_analysis(self, message_id: UUID) -> MessageAnalysis | None:
        return await self.session.scalar(
            select(MessageAnalysis)
            .where(MessageAnalysis.message_id == message_id)
            .with_for_update()
        )

    async def list_analysis_issues(self, analysis_id: UUID) -> list[AnalysisIssue]:
        return list(
            await self.session.scalars(
                select(AnalysisIssue)
                .where(AnalysisIssue.analysis_id == analysis_id)
                .order_by(AnalysisIssue.created_at, AnalysisIssue.id)
            )
        )

    @staticmethod
    def _has_expired_lease(now: datetime):
        return and_(
            MessageAnalysis.analysis_status == "running",
            or_(
                MessageAnalysis.lease_until.is_(None),
                MessageAnalysis.lease_until <= now,
            ),
        )

    async def list_recoverable_message_ids(
        self, grace: float, limit: int
    ) -> list[UUID]:
        now = datetime.now(timezone.utc)
        return list(
            await self.session.scalars(
                select(MessageAnalysis.message_id)
                .join(ChatMessage, ChatMessage.id == MessageAnalysis.message_id)
                .join(DebateChat, DebateChat.id == ChatMessage.chat_id)
                .join(Debate, Debate.id == DebateChat.debate_id)
                .join(User, User.id == DebateChat.user_id)
                .where(
                    DebateChat.status != "archived",
                    Debate.status != "archived",
                    User.status == "active",
                    or_(
                        and_(
                            MessageAnalysis.analysis_status == "pending",
                            MessageAnalysis.created_at
                            <= now - timedelta(seconds=grace),
                        ),
                        self._has_expired_lease(now),
                    ),
                )
                .order_by(MessageAnalysis.created_at, MessageAnalysis.id)
                .limit(limit)
            )
        )

    async def claim_pending_analysis(
        self, message_id: UUID, token: UUID, lease_seconds: float
    ) -> UUID | None:
        now = datetime.now(timezone.utc)
        analysis_id = await self.session.scalar(
            update(MessageAnalysis)
            .where(
                MessageAnalysis.message_id == message_id,
                or_(
                    MessageAnalysis.analysis_status == "pending",
                    self._has_expired_lease(now),
                ),
            )
            .values(
                analysis_status="running",
                started_at=now,
                claim_token=token,
                lease_until=now + timedelta(seconds=lease_seconds),
            )
            .returning(MessageAnalysis.id)
        )
        if analysis_id is not None:
            invalidate_on_commit(self.session, f"analysis:{message_id}")
        return analysis_id

    async def renew_analysis_lease(
        self, analysis_id: UUID, token: UUID, lease_seconds: float
    ) -> bool:
        return (
            await self.session.scalar(
                update(MessageAnalysis)
                .where(
                    MessageAnalysis.id == analysis_id,
                    MessageAnalysis.claim_token == token,
                    MessageAnalysis.analysis_status == "running",
                )
                .values(
                    lease_until=datetime.now(timezone.utc)
                    + timedelta(seconds=lease_seconds)
                )
                .returning(MessageAnalysis.id)
            )
        ) is not None

    async def stop_analysis_attempt(
        self, analysis_id: UUID, token: UUID, *, retry: bool
    ) -> None:
        message_id = await self.session.scalar(
            update(MessageAnalysis)
            .where(
                MessageAnalysis.id == analysis_id,
                MessageAnalysis.analysis_status == "running",
                MessageAnalysis.claim_token == token,
            )
            .values(
                analysis_status="pending" if retry else "failed",
                completed_at=None if retry else datetime.now(timezone.utc),
                claim_token=None,
                lease_until=None,
            )
            .returning(MessageAnalysis.message_id)
        )
        if message_id:
            invalidate_on_commit(self.session, f"analysis:{message_id}")
            if not retry:
                await self.notify_analysis_changed(message_id, "failed")

    async def notify_analysis_changed(
        self, message_id: UUID, status: Literal["completed", "failed"]
    ) -> None:
        await self.session.execute(
            select(
                func.pg_notify(
                    ANALYSIS_EVENT_CHANNEL,
                    func.json_build_object(
                        "chat_id",
                        ChatMessage.chat_id,
                        "message_id",
                        ChatMessage.id,
                        "status",
                        status,
                    ).cast(Text),
                )
            ).where(ChatMessage.id == message_id)
        )

    async def persist_completed_analysis(
        self,
        analysis_id: UUID,
        message_id: UUID,
        *,
        values: dict[str, Any],
        issues: list[dict[str, Any]],
        token: UUID | None = None,
    ) -> DebateChat | None:
        chat = await self.session.scalar(
            select(DebateChat)
            .join(ChatMessage)
            .where(ChatMessage.id == message_id)
            .with_for_update(of=DebateChat)
        )

        analysis = await self.session.get(
            MessageAnalysis, analysis_id, with_for_update=True
        )

        if (
            analysis is None
            or analysis.analysis_status != "running"
            or analysis.claim_token != token
        ):
            return

        for field, value in values.items():
            setattr(analysis, field, value)

        analysis.analysis_status = "completed"
        analysis.completed_at = datetime.now(timezone.utc)
        analysis.claim_token = analysis.lease_until = None

        await self.session.execute(
            delete(AnalysisIssue).where(AnalysisIssue.analysis_id == analysis_id)
        )
        self.session.add_all(
            AnalysisIssue(analysis_id=analysis_id, **issue) for issue in issues
        )

        await self.session.execute(
            update(ChatMessage)
            .where(ChatMessage.id == message_id)
            .values(is_substantive=values["is_substantive"])
        )
        await self.notify_analysis_changed(message_id, "completed")
        return chat
