from dataclasses import dataclass


@dataclass(frozen=True)
class AutomaticDebateSettings:
    offer_count: int = 3
    candidate_count: int = 12
    recent_debates: int = 100
    recent_topics: int = 5
    minimum_answers: int = 6
    minimum_debates: int = 2
    strong_score: float = 75
    challenge_floor: float = 55
    interest_weight: float = 0.60
    strength_weight: float = 0.25
    exploration_weight: float = 0.15
    level_defaults: tuple[tuple[str, int], ...] = (
        ("beginner", 1),
        ("intermediate", 2),
        ("advanced", 3),
    )
