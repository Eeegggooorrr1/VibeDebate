import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from vibedebate.ai.providers.exceptions import AIInvalidResponseError, AITransientError

from .policy import AIRetryPolicy
from .state import RetryState

T = TypeVar("T")


@dataclass
class AIRetryService:
    policy: AIRetryPolicy
    state: RetryState

    async def run(self, operation: Callable[[], Awaitable[T]]) -> T:
        if self.state.active:
            return await operation()

        with self.state.scope():
            for attempt in range(self.policy.settings.ai_retry_count + 1):
                try:
                    return await operation()
                except (AITransientError, AIInvalidResponseError) as error:
                    if not self.policy.can_retry(attempt, error):
                        raise

                    self.state.request_repair(isinstance(error, AIInvalidResponseError))
                    await asyncio.sleep(self.policy.delay(attempt, error))
