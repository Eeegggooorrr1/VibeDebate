from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.models.debate import ChatMessage
from vibedebate.schemas.responses.debate import MessageResponse


@dataclass
class AnalysisEvidenceRepository:
    factory: async_sessionmaker[AsyncSession]

    async def candidates(
        self, chat_id: UUID, through: int, source_ids: list[UUID], initial_count: int
    ) -> list[MessageResponse]:
        query = select(ChatMessage).where(
            ChatMessage.chat_id == chat_id,
            ChatMessage.sequence_no <= through,
            ChatMessage.generation_status == "completed",
        )
        async with self.factory() as session:
            initial = list(
                await session.scalars(
                    query.order_by(ChatMessage.sequence_no).limit(initial_count)
                )
            )
            sources = (
                list(await session.scalars(query.where(ChatMessage.id.in_(source_ids))))
                if source_ids
                else []
            )
            by_id = {message.id: message for message in initial + sources}
            order = list(
                dict.fromkeys([message.id for message in initial] + source_ids)
            )
            return [
                MessageResponse.model_validate(by_id[key])
                for key in order
                if key in by_id
            ]
