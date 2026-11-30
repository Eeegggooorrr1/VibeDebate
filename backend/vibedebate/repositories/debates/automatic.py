from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.analysis import MessageAnalysis
from vibedebate.models.catalog import Topic, TopicCategory
from vibedebate.models.debate import ChatMessage, Debate, DebateChat
from vibedebate.schemas.internal.automatic import AutomaticTopic, PracticeSample


def recent_debates(user_id: UUID, limit: int):
    return (
        select(Debate.id, Debate.topic_id)
        .where(Debate.user_id == user_id)
        .order_by(Debate.created_at.desc(), Debate.id)
        .limit(limit)
        .subquery()
    )


@dataclass
class AutomaticDebateRepository:
    session: AsyncSession

    async def list_recent_practice_samples(
        self, user_id: UUID, limit: int
    ) -> list[PracticeSample]:
        recent = recent_debates(user_id, limit)
        rows = await self.session.execute(
            select(
                recent.c.id,
                Topic.category_id,
                DebateChat.difficulty,
                func.count(),
                func.avg(MessageAnalysis.overall_score),
            )
            .select_from(recent)
            .outerjoin(Topic, Topic.id == recent.c.topic_id)
            .join(DebateChat, DebateChat.debate_id == recent.c.id)
            .join(ChatMessage, ChatMessage.chat_id == DebateChat.id)
            .join(MessageAnalysis, MessageAnalysis.message_id == ChatMessage.id)
            .where(
                ChatMessage.role == "user",
                ChatMessage.generation_status == "completed",
                MessageAnalysis.analysis_status == "completed",
                MessageAnalysis.is_substantive.is_(True),
                MessageAnalysis.overall_score.is_not(None),
            )
            .group_by(recent.c.id, Topic.category_id, DebateChat.difficulty)
        )
        return [
            PracticeSample(debate, category, difficulty, count, float(score))
            for debate, category, difficulty, count, score in rows
        ]

    async def recent_topics(self, user_id: UUID, limit: int) -> set[UUID]:
        return set(
            await self.session.scalars(
                select(Debate.topic_id)
                .where(Debate.user_id == user_id, Debate.topic_id.is_not(None))
                .group_by(Debate.topic_id)
                .order_by(func.max(Debate.created_at).desc(), Debate.topic_id)
                .limit(limit)
            )
        )

    async def list_basic_debate_topics(
        self, topic_id: UUID | None = None
    ) -> list[AutomaticTopic]:
        query = (
            select(Topic, TopicCategory.name)
            .join(TopicCategory)
            .where(
                Topic.is_active.is_(True),
                TopicCategory.is_active.is_(True),
                Topic.is_available_in_basic_mode.is_(True),
                func.jsonb_array_length(Topic.default_positions) >= 2,
            )
            .order_by(Topic.id)
        )
        if topic_id is not None:
            query = query.where(Topic.id == topic_id)

        rows = await self.session.execute(query)
        topics = []
        for topic, category in rows:
            positions = tuple(
                dict.fromkeys(
                    p.strip()
                    for p in topic.default_positions
                    if isinstance(p, str) and p.strip()
                )
            )
            if len({position.casefold() for position in positions}) >= 2:
                topics.append(
                    AutomaticTopic(
                        topic.id,
                        topic.category_id,
                        category,
                        topic.title,
                        topic.description,
                        positions,
                    )
                )
        return topics
