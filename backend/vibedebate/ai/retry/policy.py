import random
from dataclasses import dataclass

from vibedebate.ai.providers.exceptions import AIInvalidResponseError, AITransientError

from .config import RetrySettings


@dataclass(frozen=True)
class AIRetryPolicy:
    settings: RetrySettings

    def can_retry(self, attempt: int, error: Exception) -> bool:
        return attempt < self.settings.ai_retry_count and isinstance(
            error, (AITransientError, AIInvalidResponseError)
        )

    def delay(self, attempt: int, error: Exception) -> float:
        delay = random.uniform(
            0,
            min(
                self.settings.ai_retry_max_delay_seconds,
                self.settings.ai_retry_base_delay_seconds * 2**attempt,
            ),
        )
        retry_after = getattr(error, "retry_after", None)
        return min(
            self.settings.ai_retry_max_delay_seconds, max(delay, retry_after or 0)
        )
