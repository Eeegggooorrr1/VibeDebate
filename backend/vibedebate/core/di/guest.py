from collections.abc import AsyncIterator
from typing import NewType

from dishka import Provider, Scope, provide
from limits.aio.storage import RedisStorage
from limits.aio.strategies import MovingWindowRateLimiter
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from vibedebate.ai.providers.deepseek.config import DeepSeekSettings
from vibedebate.core.config.cache import CacheSettings
from vibedebate.repositories.guest.budget import PostgresGuestBudgetRepository
from vibedebate.repositories.guest.challenges import RedisGuestChallengeRepository
from vibedebate.repositories.guest.rate_limits import RedisGuestRateLimits
from vibedebate.services.guest.budget import GuestCostPolicy
from vibedebate.services.guest.challenge import GuestChallengeService
from vibedebate.services.guest.config import GuestProtectionSettings
from vibedebate.services.guest.interfaces import (
    GuestBudgetRepository,
    GuestChallengeRepository,
    GuestRateLimits,
)
from vibedebate.services.guest.service import GuestDebateService

GuestProtectionRedis = NewType("GuestProtectionRedis", Redis)


class GuestProvider(Provider):
    budget = provide(
        PostgresGuestBudgetRepository, provides=GuestBudgetRepository, scope=Scope.APP
    )
    rates = provide(RedisGuestRateLimits, provides=GuestRateLimits, scope=Scope.APP)
    challenges = provide(GuestChallengeService, scope=Scope.APP)
    guest = provide(GuestDebateService, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def settings(self) -> GuestProtectionSettings:
        return GuestProtectionSettings()

    @provide(scope=Scope.APP)
    async def redis(
        self, cache: CacheSettings, settings: GuestProtectionSettings
    ) -> AsyncIterator[GuestProtectionRedis]:
        timeout = settings.guest_protection_redis_timeout_seconds
        client = Redis.from_url(
            cache.redis_url,
            socket_timeout=timeout,
            socket_connect_timeout=timeout,
            retry=Retry(NoBackoff(), 0),
        )
        try:
            yield GuestProtectionRedis(client)
        finally:
            await client.aclose()

    @provide(scope=Scope.APP)
    def limits(
        self, redis: GuestProtectionRedis, settings: CacheSettings
    ) -> MovingWindowRateLimiter:
        storage = RedisStorage(
            settings.redis_url,
            connection_pool=redis.connection_pool,
            implementation="redispy",
            key_prefix=f"{settings.cache_namespace}:guest:limits",
        )
        return MovingWindowRateLimiter(storage)

    @provide(scope=Scope.APP)
    def issued_challenges(
        self, redis: GuestProtectionRedis, settings: CacheSettings
    ) -> GuestChallengeRepository:
        return RedisGuestChallengeRepository(redis, settings.cache_namespace)

    @provide(scope=Scope.APP)
    def costs(
        self, settings: GuestProtectionSettings, provider: DeepSeekSettings
    ) -> GuestCostPolicy:
        return GuestCostPolicy(settings, provider.deepseek_model)
