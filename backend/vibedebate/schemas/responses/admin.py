from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from vibedebate.models.enums import UserStatus


class UsageTotals(BaseModel):
    requests: int = 0
    completed: int = 0
    failed: int = 0
    blocked: int = 0
    cancelled: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0
    usage_reported: int = 0
    cost_usd: Decimal = Decimal(0)
    p95_latency_ms: float | None = None


class UsageDay(UsageTotals):
    day: date


class UsageGroup(UsageTotals):
    key: str


class CostTotal(BaseModel):
    currency: str
    amount: Decimal
    requests: int
    estimated: bool


class UsageReport(BaseModel):
    totals: UsageTotals
    days: list[UsageDay]
    groups: list[UsageGroup]
    costs: list[CostTotal]
    options: dict[str, list[str]]


class ActivityTotals(BaseModel):
    active_users: int = 0
    registrations: int = 0
    debates: int = 0
    chats: int = 0
    messages: int = 0
    mastered_chats: int = 0
    analyses: int = 0
    analysis_failures: int = 0


class ActivityDay(ActivityTotals):
    day: date


class IssueCount(BaseModel):
    key: str
    count: int


class DashboardReport(BaseModel):
    totals: ActivityTotals
    days: list[ActivityDay]
    issues: list[IssueCount]


class UserActivity(BaseModel):
    id: UUID
    display_name: str | None
    status: UserStatus
    created_at: datetime
    last_request_at: datetime | None = None
    requests: int = 0
    tokens: int = 0
    cost_usd: Decimal = Decimal(0)
    chats: int = 0
    signals: list[str] = Field(default_factory=list)


class UserList(BaseModel):
    items: list[UserActivity]
    total: int


class ModerationEvent(BaseModel):
    action: str
    reason: str
    created_at: datetime


class UserDetails(BaseModel):
    user: UserActivity
    activity: DashboardReport
    usage: UsageReport
    moderation: list[ModerationEvent]


class UsageEvent(BaseModel):
    id: UUID
    user_id: UUID
    created_at: datetime
    operation_type: str
    provider: str
    model: str
    status: str
    latency_ms: int
    input_tokens: int
    output_tokens: int
    estimated_cost: Decimal | None = None
    currency: str = "USD"


class EventList(BaseModel):
    items: list[UsageEvent]
    total: int
