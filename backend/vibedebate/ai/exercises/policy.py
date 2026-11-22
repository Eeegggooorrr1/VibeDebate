from dataclasses import dataclass

from .config import ExerciseSettings
from .dto import Kind


@dataclass(frozen=True)
class ExercisePolicy:
    settings: ExerciseSettings

    def kinds(self, issue_type: str) -> tuple[Kind, ...]:
        return self.settings.issue_kinds.get(issue_type, self.settings.fallback_kinds)
