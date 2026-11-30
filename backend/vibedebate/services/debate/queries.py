from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.core.db import transaction
from vibedebate.repositories.debates.reads import ChatReadRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.responses.debate import (
    DebateResponse,
    DebateDetail,
    ChatResponse,
    MessageResponse,
)
from vibedebate.services.debate.analysis import AnalysisService


from vibedebate.services.debate.shared import resolve_active_user_id


@dataclass
class DebateQueryService:
    factory: async_sessionmaker[AsyncSession]
    analyses: AnalysisService
    reads: ChatReadRepository

    async def list_debates(
        self,
        current: CurrentUser,
        limit: int,
        offset: int,
    ) -> list[DebateResponse]:
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

        return await self.reads.list_user_debates(user_id, limit, offset)

    async def get_debate_detail(
        self,
        current: CurrentUser,
        debate_id: UUID,
    ) -> DebateDetail:
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

        return await self.reads.get_debate_detail(user_id, debate_id)

    async def get_message_analysis(
        self,
        current: CurrentUser,
        message_id: UUID,
        *,
        retry=False,
    ):
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

        return await self.analyses.get_message_analysis(
            user_id, message_id, retry=retry
        )

    async def get_chat(
        self,
        current: CurrentUser,
        chat_id: UUID,
    ) -> ChatResponse:
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

        return await self.reads.get_chat_detail(user_id, chat_id)

    async def list_chat_messages(
        self,
        current: CurrentUser,
        chat_id: UUID,
        limit: int,
        offset: int,
        after_sequence: int = 0,
    ) -> list[MessageResponse]:
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

        return await self.reads.list_chat_messages(
            user_id, chat_id, limit, offset, after_sequence
        )

    async def list_chat_analyses(
        self,
        current: CurrentUser,
        chat_id: UUID,
        message_ids: list[UUID],
        *,
        fresh: bool = False,
    ):
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)

        await self.reads.ensure_analyzable_messages(user_id, chat_id, message_ids)
        return await self.reads.list_message_analyses(message_ids, fresh=fresh)

    async def authorize_chat(self, current: CurrentUser, chat_id: UUID) -> None:
        async with transaction(self.factory) as session:
            user_id = await resolve_active_user_id(session, current)
        await self.reads.ensure_chat_access(user_id, chat_id)
