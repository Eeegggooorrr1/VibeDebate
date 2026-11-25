from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class PracticeSample:
    debate_id: UUID
    category_id: UUID | None
    difficulty: int
    answers: int
    score: float


@dataclass(frozen=True)
class AutomaticTopic:
    id: UUID
    category_id: UUID
    category: str
    title: str
    description: str
    positions: tuple[str, ...]
