from typing import Protocol

from .dto import UsageEvent


class AIUsageRepository(Protocol):
    async def record(self, event: UsageEvent) -> None: ...
