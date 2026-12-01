from dataclasses import dataclass

from limits import RateLimitItemPerSecond
from limits.aio.strategies import MovingWindowRateLimiter
from limits.errors import StorageError
from redis.exceptions import RedisError

from vibedebate.services.guest.config import GuestProtectionSettings
from vibedebate.services.guest.exceptions import (
    GuestProtectionUnavailableError,
    GuestRateLimitedError,
)


@dataclass(frozen=True)
class RedisGuestRateLimits:
    limiter: MovingWindowRateLimiter
    settings: GuestProtectionSettings

    async def check_reply(self, identity: str) -> None:
        settings = self.settings
        await self._require(settings.guest_reply_requests_per_ip_per_minute, 60, "reply", identity)
        await self._require(
            settings.guest_reply_requests_per_ip_per_rolling_day, 86400, "reply", identity
        )

    async def check_challenge(self, identity: str) -> None:
        settings = self.settings
        await self._require(settings.guest_challenge_requests_per_ip_per_minute, 60, "challenge", identity)
        await self._require(settings.guest_challenge_requests_global_per_minute, 60, "challenge", "all")

    async def needs_challenge(self, identity: str) -> bool:
        settings = self.settings
        ip_allowed = await self._take(
            settings.guest_unverified_replies_per_ip_per_ten_minutes, 600, "unverified", identity
        )
        global_allowed = await self._take(
            settings.guest_unverified_replies_global_per_minute, 60, "unverified", "all"
        )
        return not (ip_allowed and global_allowed)

    async def _require(self, count: int, seconds: int, scope: str, identity: str) -> None:
        if not await self._take(count, seconds, scope, identity):
            raise GuestRateLimitedError()

    async def _take(self, count: int, seconds: int, scope: str, identity: str) -> bool:
        if not count:
            return False
        try:
            return await self.limiter.hit(RateLimitItemPerSecond(count, seconds), scope, identity)
        except (RedisError, StorageError) as error:
            raise GuestProtectionUnavailableError() from error
