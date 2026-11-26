from dataclasses import dataclass


@dataclass(frozen=True)
class SkillsSettings:
    period_days: int = 30
    rubric_max_score: int = 4
    dimensions: tuple[str, ...] = (
        "logical_validity",
        "evidence_quality",
        "counterargument_handling",
    )
