from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

GamePhase = Literal[
    "player_argument",
    "opponent_rebuttal",
    "opponent_argument",
    "player_rebuttal",
    "judging",
    "completed",
]
Tactic = Literal["consequence", "counterexample", "alternative", "principle"]


class GameTopic(BaseModel):
    id: UUID
    title: str
    category: str
    positions: tuple[str, str]


class GameCard(BaseModel):
    number: int
    tactic: Tactic
    title: str
    hint: str


class GameRound(BaseModel):
    number: int
    initiator: Literal["player", "opponent"]
    card_number: int
    tactic: Tactic
    card_title: str
    argument: str
    rebuttal: str | None = None


class GameVerdict(BaseModel):
    winner: Literal["player", "opponent", "draw"]
    deciding_round: int
    reason: str
    alternative: str


class GameSummary(BaseModel):
    id: UUID
    topic_title: str
    player_position: str
    updated_at: datetime
    completed: bool


class GameDetail(GameSummary):
    opponent_position: str
    difficulty: int
    rematch_of: UUID | None
    player_cards: list[GameCard]
    rounds: list[GameRound]
    phase: GamePhase
    round_number: int
    version: int
    move_limit: int
    verdict: GameVerdict | None
