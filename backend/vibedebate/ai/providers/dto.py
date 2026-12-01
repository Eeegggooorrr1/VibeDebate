from typing import Literal

from pydantic import BaseModel, Field


class AIMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class AIUsage(BaseModel):
    reported: bool = True
    cached_input_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class AIResult(BaseModel):
    content: str
    usage: AIUsage = Field(default_factory=AIUsage)


class AIChunk(BaseModel):
    delta: str = ""
    usage: AIUsage | None = None
    finished: bool = False


class AIGenerationOptions(BaseModel):
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
