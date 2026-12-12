from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class GameOutput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class CardDraft(GameOutput):
    title: str = Field(min_length=3, max_length=72)
    hint: str = Field(min_length=3, max_length=180)


class DeckDraft(GameOutput):
    consequence: CardDraft
    counterexample: CardDraft
    alternative: CardDraft
    principle: CardDraft


class GameTopicReview(GameOutput):
    accepted: bool = Field(strict=True)


class GameReply(GameOutput):
    text: str = Field(min_length=1)


class GameOpening(GameReply):
    card_number: int = Field(ge=1, le=4)


class NormalizedRound(GameOutput):
    argument: str = Field(min_length=1, max_length=500)
    rebuttal: str = Field(min_length=1, max_length=500)


class NormalizedGame(GameOutput):
    rounds: list[NormalizedRound] = Field(min_length=4, max_length=4)


class JudgeDecision(GameOutput):
    strongest_a: str = Field(min_length=8, max_length=1100)
    strongest_b: str = Field(min_length=8, max_length=1100)
    winner: Literal["A", "B", "draw"]
    deciding_round: int = Field(ge=1, le=4)
    reason: Annotated[str, StringConstraints(min_length=8, max_length=600)]
    alternative: Annotated[str, StringConstraints(min_length=8, max_length=320)]
