from pydantic import Field

from vibedebate.core.config.base import EnvSettings


class RetrySettings(EnvSettings):
    ai_retry_count: int = Field(default=2, ge=0, le=10, validation_alias="AI_MAX_RETRIES_AFTER_INITIAL_ATTEMPT")
    ai_retry_base_delay_seconds: float = Field(default=0.5, ge=0, le=30)
    ai_retry_max_delay_seconds: float = Field(default=8, ge=0, le=120)
