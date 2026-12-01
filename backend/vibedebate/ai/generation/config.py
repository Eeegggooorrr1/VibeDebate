from pydantic import Field

from vibedebate.core.config.base import EnvSettings


class GenerationSettings(EnvSettings):
    ai_max_context_chars: int = Field(default=60000, ge=1000, validation_alias="AI_MAX_CONTEXT_CHARACTERS")
