"""Real Redis + PostgreSQL checks for cached repository contracts."""

import asyncio
import hashlib
from collections.abc import AsyncIterator
from contextlib import contextmanager
from uuid import uuid4

import pytest
from dishka import Provider, Scope, provide, make_async_container
from pydantic import TypeAdapter
from redis.asyncio import Redis
from sqlalchemy import event, delete
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import DatabaseSettings, SeedSettings
from vibedebate.core.config.cache import CacheSettings
from vibedebate.core.db import transaction
from vibedebate.core.di.infrastructure import InfrastructureProvider
from vibedebate.core.di.debate import DebateProvider
from vibedebate.repositories.redis_cache.repository import RedisCacheRepository
from vibedebate.repositories.redis_cache.scripts import RedisCacheScripts
from vibedebate.models import User
from vibedebate.models.analysis import MessageAnalysis
from vibedebate.models.debate import Debate, DebateChat, ChatMessage
from vibedebate.repositories.cache.interfaces import CacheRepository
from vibedebate.repositories.cache.read_cache import ReadCache
from vibedebate.repositories.catalog.reads import (
    CatalogReadRepository,
    CachedCatalogReadRepository,
    PostgresCatalogReadRepository,
)
from vibedebate.repositories.debates.reads import ChatReadRepository
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.repositories.debates.turn_context import TurnContextRepositoryFactory
from vibedebate.services.debate.exceptions import (
    ChatNotFoundError,
    MessageNotAnalyzableError,
)
from test_user import migrate_test_database


@contextmanager
def queries(engine):
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", capture)
    try:
        yield statements
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", capture)


@pytest.mark.asyncio
async def test_redis_fencing_coalescing_and_outage():
    settings = CacheSettings(
        redis_url=CacheSettings().redis_url,
        cache_namespace=f"test:{uuid4()}",
        cache_max_entry_bytes=1024,
        _env_file=None,
    )
    client = Redis.from_url(settings.redis_url, socket_timeout=1)
    scripts = RedisCacheScripts.load()
    repository = RedisCacheRepository(client, settings, scripts)
    cache = ReadCache(repository, settings)
    adapter = TypeAdapter(list[int])
    calls = 0

    async def load():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return [calls]

    try:
        await client.ping()
        results = await asyncio.gather(
            *[cache.load("same", ["source"], adapter, load, 30) for _ in range(10)]
        )
        assert results == [[1]] * 10
        assert calls == 1
        results[0].append(99)
        assert await cache.load("same", ["source"], adapter, load, 30) == [1]

        await repository.invalidate({"source"})
        assert await cache.load("same", ["source"], adapter, load, 30) == [2]

        async def interleaved_read():
            await repository.invalidate({"race"})
            return [100]

        assert await cache.load("race", ["race"], adapter, interleaved_read, 30) == [
            100
        ]
        assert await cache.load("race", ["race"], adapter, load, 30) == [3]

        # Cached data cannot become reachable after its generation key is evicted.
        await client.delete(f"{settings.cache_namespace}:generation:source")
        assert await cache.load("same", ["source"], adapter, load, 30) == [4]

        broken_client = Redis.from_url(
            "redis://127.0.0.1:1/0", socket_connect_timeout=0.05
        )
        try:
            fallback = ReadCache(
                RedisCacheRepository(broken_client, settings, scripts), settings
            )
            assert await fallback.load("any", ["any"], adapter, load, 30) == [5]
        finally:
            await broken_client.aclose()

        generations = await repository.generations(["corrupt"])
        key = f"read:{hashlib.sha256(b'corrupt').hexdigest()}:{generations[0]}"
        await repository.put(key, b"not JSON", 30, ["corrupt"], generations)
        assert await cache.load("corrupt", ["corrupt"], adapter, load, 30) == [6]
        assert 0 < await client.ttl(f"{settings.cache_namespace}:{key}") <= 30

        oversized_calls = 0

        async def oversized():
            nonlocal oversized_calls
            oversized_calls += 1
            return "x" * 2048

        for _ in range(2):
            assert (
                await cache.load("large", ["large"], TypeAdapter(str), oversized, 30)
                == "x" * 2048
            )
        assert oversized_calls == 2
    finally:
        keys = [key async for key in client.scan_iter(f"{settings.cache_namespace}:*")]
        if keys:
            await client.delete(*keys)
        await client.aclose()


def test_cached_reads_commit_rollback_access_and_query_counts(migrate_test_database):
    async def run():
        settings = CacheSettings(
            redis_url=CacheSettings().redis_url,
            cache_namespace=f"test:{uuid4()}",
            _env_file=None,
        )

        class Config(Provider):
            @provide(scope=Scope.APP, override=True)
            async def engine(
                self, settings: DatabaseSettings
            ) -> AsyncIterator[AsyncEngine]:
                engine = create_async_engine(
                    settings.url, pool_size=1, max_overflow=0, pool_timeout=0.5
                )
                try:
                    yield engine
                finally:
                    await engine.dispose()

            @provide(scope=Scope.APP)
            def catalog_reads(
                self, factory: async_sessionmaker[AsyncSession], cache: ReadCache
            ) -> CatalogReadRepository:
                return CachedCatalogReadRepository(
                    PostgresCatalogReadRepository(factory), cache
                )

            @provide(scope=Scope.APP)
            def database(self) -> DatabaseSettings:
                return DatabaseSettings(postgres_db="vibedebate_test")

            @provide(scope=Scope.APP, override=True)
            def cache_settings(self) -> CacheSettings:
                return settings

        container = make_async_container(
            InfrastructureProvider(), DebateProvider(), Config()
        )
        factory = await container.get(async_sessionmaker[AsyncSession])
        engine = await container.get(AsyncEngine)
        reads = await container.get(ChatReadRepository)
        cache = await container.get(ReadCache)
        catalog = await container.get(CatalogReadRepository)
        owner = other = chat_id = debate_id = None
        try:
            async with transaction(factory) as session:
                await SeedService(session, SeedSettings()).load_data()
                owner = User(keycloak_sub=str(uuid4()))
                other = User(keycloak_sub=str(uuid4()))
                session.add_all([owner, other])
                await session.flush()
                persona = await DebateRepository(session).get_available_opponent(None, 1)
                debate = Debate(
                    user_id=owner.id,
                    mode="advanced",
                    custom_topic="Cache",
                    topic_title="Cache",
                    user_position="A",
                    opponent_position="B",
                )
                session.add(debate)
                await session.flush()
                chat = DebateChat(
                    debate_id=debate.id,
                    user_id=owner.id,
                    side="attack",
                    title="Initial",
                    description="",
                    seed_claim="Claim",
                    user_role="attacker",
                    opponent_persona_id=persona.id,
                    difficulty=1,
                )
                session.add(chat)
                await session.flush()
                chat_id, debate_id = chat.id, debate.id
                messages = [
                    ChatMessage(
                        chat_id=chat.id,
                        sequence_no=i + 1,
                        role="user",
                        content=f"Answer {i}",
                        generation_status="completed",
                    )
                    for i in range(12)
                ]
                session.add_all(messages)
                await session.flush()
                ids = [m.id for m in messages]
                session.add_all(
                    [
                        MessageAnalysis(message_id=mid, analysis_status="completed")
                        for mid in ids
                    ]
                )

            with queries(engine) as cold:
                first = await catalog.categories()
            with queries(engine) as warm:
                assert await catalog.categories() == first
            assert len(cold) == 1 and len(warm) == 0

            with queries(engine) as cold:
                batch = await reads.list_message_analyses(ids)
            with queries(engine) as warm:
                assert await reads.list_message_analyses(ids) == batch
            assert len(cold) == 1 and len(warm) == 0
            assert all("FOR UPDATE" not in sql.upper() for sql in cold)
            assert all(sql.lstrip().upper().startswith("SELECT") for sql in cold)

            await reads.ensure_analyzable_messages(owner.id, chat_id, ids)
            with pytest.raises(ChatNotFoundError):
                await reads.ensure_analyzable_messages(other.id, chat_id, ids)
            with pytest.raises(MessageNotAnalyzableError):
                await reads.ensure_analyzable_messages(owner.id, chat_id, [uuid4()])

            assert (await reads.get_chat_detail(owner.id, chat_id)).title == "Initial"
            with pytest.raises(RuntimeError):
                async with transaction(factory) as session:
                    row = await DebateRepository(session).get_owned_chat(chat_id, owner.id)
                    row.title = "Rolled back"
                    await session.flush()
                    raise RuntimeError("rollback")
            assert (await reads.get_chat_detail(owner.id, chat_id)).title == "Initial"
            async with transaction(factory) as session:
                row = await DebateRepository(session).get_owned_chat(chat_id, owner.id)
                row.title = "Committed"
            assert (await reads.get_chat_detail(owner.id, chat_id)).title == "Committed"
            assert (await reads.get_debate_detail(owner.id, debate_id)).chats[
                0
            ].title == "Committed"

            page = await reads.list_chat_messages(owner.id, chat_id, 100, 0)
            tail = await reads.completed_tail(chat_id)
            assert len(page) == len(tail) == 12
            assert [
                m.sequence_no
                for m in await reads.list_chat_messages(owner.id, chat_id, 100, 0, 10)
            ] == [11, 12]
            async with transaction(factory) as session:
                session.add(
                    ChatMessage(
                        chat_id=chat_id,
                        sequence_no=13,
                        role="assistant",
                        content="New",
                        generation_status="completed",
                    )
                )
            assert len(await reads.list_chat_messages(owner.id, chat_id, 100, 0)) == 13
            assert len(await reads.completed_tail(chat_id)) == 13

            # With a one-connection pool, context misses must use the existing
            # transaction. Uncommitted messages must never leak into the cache.
            contexts = await container.get(TurnContextRepositoryFactory)
            with pytest.raises(RuntimeError):
                async with transaction(factory) as session:
                    repo = DebateRepository(session)
                    await repo.get_owned_chat(chat_id, owner.id, lock=True)
                    session.add(
                        ChatMessage(
                            chat_id=chat_id,
                            sequence_no=14,
                            role="user",
                            content="Uncommitted",
                            generation_status="completed",
                        )
                    )
                    await session.flush()
                    await cache.repository.invalidate({f"messages:{chat_id}"})
                    assert len(await contexts.for_debate_repository(repo).list_completed_history(chat_id, 13)) == 13
                    raise RuntimeError("rollback")
            assert len(await reads.completed_tail(chat_id)) == 13

            async with transaction(factory) as session:
                long_chat = DebateChat(
                    debate_id=debate_id,
                    user_id=owner.id,
                    side="attack",
                    title="Long",
                    description="",
                    seed_claim="Claim",
                    user_role="attacker",
                    opponent_persona_id=persona.id,
                    difficulty=1,
                )
                session.add(long_chat)
                await session.flush()
                long_id = long_chat.id
                session.add_all(
                    [
                        ChatMessage(
                            chat_id=long_id,
                            sequence_no=i + 1,
                            role="user",
                            content=f"Long {i}",
                            generation_status="completed",
                        )
                        for i in range(205)
                    ]
                )
            assert len(await reads.completed_tail(long_id)) == 100
            async with transaction(factory) as session:
                context_repo = contexts.for_debate_repository(DebateRepository(session))
                full = await context_repo.list_completed_history(long_id, 205)
                historical = await context_repo.list_completed_history(long_id, 190)
                assert [m.sequence_no for m in full] == list(range(1, 206))
                assert [m.sequence_no for m in historical] == list(range(1, 191))

            async with transaction(factory) as session:
                await DebateRepository(session).archive_debate(debate_id, owner.id)
            with pytest.raises(ChatNotFoundError):
                await reads.get_chat_detail(owner.id, chat_id)
            with pytest.raises(ChatNotFoundError):
                await reads.list_chat_messages(owner.id, chat_id, 100, 0)
        finally:
            if owner is not None:
                async with transaction(factory) as session:
                    await session.execute(
                        delete(User).where(User.id.in_([owner.id, other.id]))
                    )
            repository = await container.get(CacheRepository)
            client = repository.client
            keys = [
                key async for key in client.scan_iter(f"{settings.cache_namespace}:*")
            ]
            if keys:
                await client.delete(*keys)
            await container.close()

    asyncio.run(run())
