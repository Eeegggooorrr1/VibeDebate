from pydantic import Field

from vibedebate.core.config.base import EnvSettings


class DebateAISettings(EnvSettings):
    defense_chat_count: int = Field(default=3, ge=1, le=10)
