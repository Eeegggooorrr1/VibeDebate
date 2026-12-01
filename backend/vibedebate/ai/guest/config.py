from pydantic import Field

from vibedebate.core.config.base import EnvSettings


class GuestDebateSettings(EnvSettings):
    max_output_tokens: int = Field(
        default=160, ge=32, le=512, validation_alias="GUEST_DEEPSEEK_MAX_OUTPUT_TOKENS"
    )
