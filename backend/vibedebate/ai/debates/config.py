from pydantic import Field

from vibedebate.core.config.base import EnvSettings


class DebateAISettings(EnvSettings):
    defense_chat_count: int = Field(default=3, ge=1, le=10, validation_alias="DEFAULT_DEBATE_DEFENSE_CHAT_COUNT")
    subtopic_review_temperature: float = Field(default=0, ge=0, le=2)
