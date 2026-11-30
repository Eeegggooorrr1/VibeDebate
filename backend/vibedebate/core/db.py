from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from vibedebate.core.config import DatabaseSettings
from vibedebate.repositories.cache.invalidation import publish_invalidations


def create_engine(
    settings: DatabaseSettings,
) -> AsyncEngine:
    return create_async_engine(settings.url, pool_pre_ping=True)


@asynccontextmanager
async def transaction(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        async with session.begin():
            yield session
        await publish_invalidations(session)
