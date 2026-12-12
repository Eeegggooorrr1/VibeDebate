from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel
from vibedebate.services.payments.dto import PaymentQuote


class DayUsage(BaseModel):
    day: date
    percent: float


class UsageReport(BaseModel):
    plan: Literal["free", "pro"]
    expires_at: datetime | None
    weekly_percent: float
    limit_reached: bool
    resets_at: datetime
    pro_weekly_budget_multiplier: float
    pro_checkout: PaymentQuote | None
    can_cancel_demo: bool
    days: list[DayUsage]
