from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SkillDimension(BaseModel):
    key: str
    score: int | None
    change: int | None
    answers: int


class TopicSkill(BaseModel):
    category_id: UUID
    name: str
    state: Literal["strong", "practice", "insufficient"]
    interested: bool
    answers: int
    debates: int
    can_train: bool


class SkillsReport(BaseModel):
    period_days: int
    dimensions: list[SkillDimension]
    categories: list[TopicSkill]
