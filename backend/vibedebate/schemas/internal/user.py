from dataclasses import dataclass, field
from uuid import UUID
from vibedebate.core.auth.roles import Role


@dataclass(frozen=True)
class CurrentUser:
    subject: str
    display_name: str | None
    roles: frozenset[Role]
    blocked: bool = False
    expires_at: int | None = None


@dataclass
class QuestionnaireSnapshot:
    level: str | None = None
    goals: list[str] = field(default_factory=list)
    preferred_difficulty: int | None = None
    onboarding_completed: bool = False
    interests: list[UUID] = field(default_factory=list)
