from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from vibedebate.core.exceptions import AppError
from vibedebate.models.enums import UserStatus
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.repositories.accounts.user import UserRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.responses.usage import DayUsage, UsageReport
from vibedebate.services.user.exceptions import UserBlockedError, UserDeletedError
from vibedebate.services.payments.config import PaymentSettings
from vibedebate.services.payments.dto import PaymentQuote


class UsageLimitReachedError(AppError):
    status_code = 429
    code = "usage_limit_reached"
    message = "Weekly usage limit reached"


def week_start(now: datetime):
    return now.date() - timedelta(days=now.weekday())


def reset_at(now: datetime) -> datetime:
    return datetime.combine(
        week_start(now) + timedelta(weeks=1), datetime.min.time(), timezone.utc
    )


@dataclass(frozen=True)
class UsageQuota:
    async def require(self, repository: UsageRepository, user_id: UUID) -> None:
        now = datetime.now(timezone.utc)
        budget = await repository.budget(user_id, now, week_start(now))
        if budget.used >= budget.weekly_budget_usd_nanos:
            raise UsageLimitReachedError(extra={"resets_at": reset_at(now).isoformat()})


@dataclass
class UsageService:
    repository: UsageRepository
    users: UserRepository
    payments: PaymentSettings

    async def _user_id(self, current: CurrentUser) -> UUID:
        user = await self.users.get_or_create_user(
            current.subject, current.display_name
        )
        if user.status == UserStatus.DELETED:
            raise UserDeletedError()
        if user.status == UserStatus.BANNED:
            raise UserBlockedError()
        return user.id

    async def report(self, current: CurrentUser, period: Literal["week", "month"]):
        user_id = await self._user_id(current)
        now = datetime.now(timezone.utc)
        budget = await self.repository.budget(user_id, now, week_start(now))
        days = 7 if period == "week" else 30
        first = now.date() - timedelta(days=days - 1)
        usage = await self.repository.days(user_id, first, now.date())
        plans = await self.repository.plans()
        free = plans["free"]
        pro = plans["pro"]
        dates = [first + timedelta(days=offset) for offset in range(days)]
        return UsageReport(
            plan=budget.key,
            expires_at=budget.expires_at,
            weekly_percent=percent(budget.used, budget.weekly_budget_usd_nanos),
            limit_reached=budget.used >= budget.weekly_budget_usd_nanos,
            resets_at=reset_at(now),
            pro_weekly_budget_multiplier=pro.weekly_budget_usd_nanos / free.weekly_budget_usd_nanos,
            pro_checkout=(
                PaymentQuote(
                    value=self.payments.yookassa_test_price_rub,
                    currency="RUB",
                    duration_months=pro.duration_months,
                    receipt_required=self.payments.yookassa_receipt_vat_code is not None,
                )
                if self.payments.enabled and pro.duration_months
                else None
            ),
            can_cancel_demo=budget.source == "demo",
            days=[
                DayUsage(
                    day=day, percent=percent(usage.get(day, 0), budget.weekly_budget_usd_nanos)
                )
                for day in dates
            ],
        )

    async def cancel(self, current: CurrentUser) -> None:
        await self.repository.cancel(
            await self._user_id(current), datetime.now(timezone.utc)
        )


def percent(amount: int, limit: int) -> float:
    return 100 if amount >= limit else min(99.99, round(100 * amount / limit, 2))
