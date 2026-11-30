from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.core.db import transaction
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.schemas.internal.user import CurrentUser


from vibedebate.services.debate.shared import resolve_active_user_id


@dataclass
class DebateArchiveService:
    factory: async_sessionmaker[AsyncSession]

    async def archive_debate(
        self,
        current: CurrentUser,
        debate_id: UUID,
    ) -> None:
        async with transaction(self.factory) as session:
            await DebateRepository(session).archive_debate(
                debate_id, await resolve_active_user_id(session, current)
            )

    async def archive_chat(
        self,
        current: CurrentUser,
        chat_id: UUID,
    ) -> None:
        async with transaction(self.factory) as session:
            await DebateRepository(session).archive_chat(
                chat_id, await resolve_active_user_id(session, current)
            )
