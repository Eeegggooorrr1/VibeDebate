from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select

from vibedebate.models.debate import ChatMessage
from vibedebate.repositories.cache.read_cache import ReadCache, cached_read
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.schemas.internal.catalog import PersonaConfiguration
from vibedebate.schemas.responses.debate import MessageResponse


@dataclass
class TurnContextRepository:
    source: DebateRepository

    async def get_opponent_configuration(
        self, persona_id: UUID, difficulty: int
    ) -> PersonaConfiguration:
        return PersonaConfiguration.model_validate(
            await self.source.get_available_opponent(persona_id, difficulty)
        )

    async def list_recent_messages(
        self, chat_id: UUID, through_sequence: int
    ) -> list[MessageResponse]:
        rows = await self.source.session.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.chat_id == chat_id,
                ChatMessage.sequence_no <= through_sequence,
                ChatMessage.generation_status == "completed",
            )
            .order_by(ChatMessage.sequence_no.desc())
            .limit(100)
        )
        return list(reversed([MessageResponse.model_validate(m) for m in rows]))

    async def list_completed_history(
        self, chat_id: UUID, through_sequence: int, after_sequence: int = 0
    ) -> list[MessageResponse]:
        return [
            MessageResponse.model_validate(m)
            for m in await self.source.completed_history(
                chat_id, through_sequence, after_sequence
            )
        ]

    async def get_latest_completed_sequence(
        self, chat_id: UUID, through_sequence: int
    ) -> int:
        return await self.source.completed_head(chat_id, through_sequence)


@dataclass
class CachedTurnContextRepository:
    source: TurnContextRepository
    cache: ReadCache

    @cached_read(
        PersonaConfiguration,
        key=lambda pid, difficulty: f"persona-config:{pid}:{difficulty}",
        tags=lambda *args: ["catalog"],
        ttl="cache_catalog_ttl",
    )
    async def get_opponent_configuration(
        self, persona_id: UUID, difficulty: int
    ) -> PersonaConfiguration:
        return await self.source.get_opponent_configuration(persona_id, difficulty)

    @cached_read(
        list[MessageResponse],
        key=lambda cid, through: f"tail:{cid}",
        tags=lambda cid, through: [f"messages:{cid}"],
        ttl="cache_history_ttl",
    )
    async def list_recent_messages(
        self, chat_id: UUID, through_sequence: int
    ) -> list[MessageResponse]:
        return await self.source.list_recent_messages(chat_id, through_sequence)

    async def list_completed_history(
        self, chat_id: UUID, through_sequence: int, after_sequence: int = 0
    ) -> list[MessageResponse]:
        if after_sequence:
            return await self.source.list_completed_history(
                chat_id, through_sequence, after_sequence
            )
        head = await self.source.get_latest_completed_sequence(
            chat_id, through_sequence
        )
        cached_tail = await self.list_recent_messages(chat_id, through_sequence)
        tail = [m for m in cached_tail if m.sequence_no <= through_sequence]
        if (tail[-1].sequence_no if tail else 0) != head:
            return await self.source.list_completed_history(chat_id, through_sequence)
        if len(cached_tail) == 100 and tail:
            return (
                await self.source.list_completed_history(
                    chat_id, tail[0].sequence_no - 1
                )
                + tail
            )
        return tail


@dataclass
class TurnContextRepositoryFactory:
    cache: ReadCache

    def for_debate_repository(
        self, repository: DebateRepository
    ) -> CachedTurnContextRepository:
        return CachedTurnContextRepository(
            TurnContextRepository(repository), self.cache
        )
