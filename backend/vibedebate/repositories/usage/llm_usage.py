from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.usage.dto import UsageEvent
from vibedebate.core.db import transaction
from vibedebate.models.analysis import LLMUsageEvent


@dataclass
class PostgresAIUsageRepository:
    factory: async_sessionmaker[AsyncSession]

    async def record(self, event: UsageEvent) -> None:
        async with transaction(self.factory) as session:
            session.add(LLMUsageEvent(**event.model_dump()))
