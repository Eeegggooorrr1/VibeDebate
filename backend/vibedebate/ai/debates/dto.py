from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Text = Annotated[str, Field(min_length=1, max_length=4000)]


class ChatSeed(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=300)
    description: Text
    seed_claim: Text


class ChatSuggestion(ChatSeed):
    hint: str | None = Field(default=None, min_length=1, max_length=4000)


class DebatePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    opponent_position: Text
    chats: list[ChatSeed] = Field(min_length=1, max_length=10)
