from typing import Literal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GameCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    request_id: UUID
    topic_id: UUID | None = None
    custom_topic: str | None = Field(default=None, min_length=1, max_length=2000)
    position: Literal[0, 1]
    difficulty: Literal[1, 2, 3]

    @model_validator(mode="after")
    def validate_topic(self) -> Self:
        if (self.topic_id is None) == (self.custom_topic is None):
            raise ValueError("Choose a catalog topic or enter a thesis")
        return self


class GameRematch(BaseModel):
    request_id: UUID


class GameMove(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    round_number: int = Field(ge=1, le=4)
    content: str = Field(min_length=1)
    card_number: int | None = Field(default=None, ge=1, le=4)


class GameAdvance(BaseModel):
    version: int = Field(ge=0)
