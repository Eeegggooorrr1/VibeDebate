from dataclasses import dataclass
from uuid import UUID
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from vibedebate.ai.summary.dto import ChatSummary, SummaryState
from vibedebate.core.db import transaction
from vibedebate.models.context import ChatContextSummary


@dataclass
class ChatContextSummaryRepository:
    factory: async_sessionmaker[AsyncSession]

    async def get(self, chat_id: UUID) -> SummaryState | None:
        async with self.factory() as session:
            return await self.load(session, chat_id)

    async def load(self, session: AsyncSession, chat_id: UUID) -> SummaryState | None:
        row = await session.get(ChatContextSummary, chat_id)
        return (
            SummaryState(
                summary=ChatSummary.model_validate(row.summary),
                covered_through_sequence_no=row.covered_through_sequence_no,
                version=row.version,
            )
            if row
            else None
        )

    async def save(
        self, chat_id: UUID, summary: ChatSummary, through: int, expected_version: int
    ) -> bool:
        statement = insert(ChatContextSummary).values(
            chat_id=chat_id,
            summary=summary.model_dump(),
            covered_through_sequence_no=through,
            version=expected_version + 1,
        )
        if expected_version == 0:
            statement = statement.on_conflict_do_nothing(
                index_elements=[ChatContextSummary.chat_id]
            )
        else:
            statement = statement.on_conflict_do_update(
                index_elements=[ChatContextSummary.chat_id],
                set_=dict(
                    summary=summary.model_dump(),
                    covered_through_sequence_no=through,
                    version=expected_version + 1,
                    updated_at=func.now(),
                ),
                where=(ChatContextSummary.version == expected_version)
                & (ChatContextSummary.covered_through_sequence_no < through),
            )
        async with transaction(self.factory) as session:
            return (
                await session.scalar(statement.returning(ChatContextSummary.version))
            ) is not None
