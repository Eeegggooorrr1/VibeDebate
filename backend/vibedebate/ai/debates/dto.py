from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator

Text = Annotated[str, Field(min_length=1, max_length=4000)]


class ChatSeed(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=300)
    description: Text
    seed_claim: Text


class ChatSuggestion(ChatSeed):
    hint: str | None = Field(default=None, min_length=1, max_length=4000)


SubtopicRefusalReason = Literal["unrelated", "not_debatable", "position_conflict"]


class SubtopicRefusal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refusal: SubtopicRefusalReason


class DefenseSeedResult(RootModel[ChatSeed | SubtopicRefusal]):
    pass


class ChatSuggestionResult(RootModel[ChatSuggestion | SubtopicRefusal]):
    pass


class SubtopicReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_conclusion: str | None = Field(max_length=300)
    input_refusal: SubtopicRefusalReason | None
    candidate_refusal: SubtopicRefusalReason | None


class DebatePlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    opponent_position: Text
    chats: list[ChatSeed] = Field(min_length=1, max_length=10)


DebateSetupIssue = Literal["topic", "user_position", "opponent_position", "no_disagreement"]


class DebateSetupRefusal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refusal: DebateSetupIssue


class DebatePlanResult(RootModel[DebatePlan | DebateSetupRefusal]):
    pass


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
