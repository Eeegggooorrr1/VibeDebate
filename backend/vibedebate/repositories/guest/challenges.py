from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from vibedebate.services.guest.exceptions import GuestProtectionUnavailableError


@dataclass(frozen=True)
class RedisGuestChallengeRepository:
    redis: Redis
    namespace: str

    async def register(self, challenge_id: str, expires_at: int) -> None:
        try:
            await self.redis.set(self._key(challenge_id), "1", exat=expires_at)
        except RedisError as error:
            raise GuestProtectionUnavailableError() from error

    async def consume(self, challenge_id: str) -> bool:
        try:
            return bool(await self.redis.getdel(self._key(challenge_id)))
        except RedisError as error:
            raise GuestProtectionUnavailableError() from error

    def _key(self, challenge_id: str) -> str:
        return f"{self.namespace}:guest:altcha:issued:{challenge_id}"
