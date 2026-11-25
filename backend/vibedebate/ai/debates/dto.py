from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


class AutomaticDebateDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    topic_number: int = Field(ge=1, strict=True)
    user_position: str = Field(min_length=1, max_length=400)
    opponent_position: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def distinct_positions(self):
        if self.user_position.casefold() == self.opponent_position.casefold():
            raise ValueError("Positions must differ")
        return self


class AutomaticDebateDrafts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    options: list[AutomaticDebateDraft]
