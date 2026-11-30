from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import Float, String, case, cast, column, func, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.analysis import MessageAnalysis
from vibedebate.models.debate import ChatMessage, DebateChat
from vibedebate.repositories.debates.automatic import recent_debates
from vibedebate.schemas.internal.automatic import PracticeSample


@dataclass
class SkillsRepository:
    session: AsyncSession

    async def dimensions(
        self,
        user_id: UUID,
        debate_limit: int,
        keys: tuple[str, ...],
        earliest: datetime,
        new_period: datetime,
    ) -> dict[tuple[str, bool], list[PracticeSample]]:
        recent = recent_debates(user_id, debate_limit)
        dimensions = (
            func.jsonb_each(MessageAnalysis.dimensions)
            .table_valued(column("key", String()), column("value", JSONB()))
            .lateral()
        )
        timestamp = func.coalesce(
            MessageAnalysis.completed_at, MessageAnalysis.created_at
        )
        current = case((timestamp >= new_period, True), else_=False)
        item = dimensions.c.value
        score = cast(item["score"].astext, Float)
        rows = await self.session.execute(
            select(
                recent.c.id, dimensions.c.key, current, func.count(), func.avg(score)
            )
            .select_from(recent)
            .join(DebateChat, DebateChat.debate_id == recent.c.id)
            .join(ChatMessage, ChatMessage.chat_id == DebateChat.id)
            .join(MessageAnalysis, MessageAnalysis.message_id == ChatMessage.id)
            .join(dimensions, true())
            .where(
                timestamp >= earliest,
                dimensions.c.key.in_(keys),
                ChatMessage.role == "user",
                ChatMessage.generation_status == "completed",
                MessageAnalysis.analysis_status == "completed",
                MessageAnalysis.is_substantive.is_(True),
                item["applicable"].as_boolean().is_(True),
                score.is_not(None),
            )
            .group_by(recent.c.id, dimensions.c.key, current)
        )
        result: dict[tuple[str, bool], list[PracticeSample]] = {}
        for debate_id, key, in_current_period, answers, average in rows:
            result.setdefault((key, in_current_period), []).append(
                PracticeSample(debate_id, None, 0, answers, float(average))
            )
        return result
