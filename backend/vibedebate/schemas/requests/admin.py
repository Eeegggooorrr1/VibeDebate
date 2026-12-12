from datetime import date, datetime, time, timedelta, timezone
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


def today() -> date:
    return datetime.now(timezone.utc).date()


class DateRange(BaseModel):
    date_from: date = Field(default_factory=lambda: today() - timedelta(days=13))
    date_to: date = Field(default_factory=today)

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if (
            not 0 <= (self.date_to - self.date_from).days < 366
            or self.date_to == date.max
        ):
            raise ValueError("Choose a period of up to 366 days")
        return self

    @property
    def start(self) -> datetime:
        return datetime.combine(self.date_from, time.min, timezone.utc)

    @property
    def stop(self) -> datetime:
        return datetime.combine(
            self.date_to + timedelta(days=1), time.min, timezone.utc
        )


class UsageFilter(DateRange):
    operation: str | None = Field(default=None, max_length=32)
    provider: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=32)


class UsageQuery(UsageFilter):
    group_by: Literal["operation", "model", "provider", "status"] = "operation"
    sort: Literal["cost", "tokens", "requests", "failed", "latency"] = "cost"


class UserListQuery(DateRange):
    user_id: UUID | None = None
    status: Literal["active", "banned", "deleted"] | None = None
    suspicious: bool = False
    sort: Literal["cost", "tokens", "suspicion", "requests", "chats", "newest"] = "cost"
    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class EventQuery(UsageFilter):
    user_id: UUID | None = None
    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
