from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class DayUsage(BaseModel):
    day: date
    percent: float


class UsageReport(BaseModel):
    plan: Literal["free", "pro"]
    expires_at: datetime | None
    weekly_percent: float
    limit_reached: bool
    resets_at: datetime
    days: list[DayUsage]
