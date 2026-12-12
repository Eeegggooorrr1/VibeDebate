from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import and_, func, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.usage import SubscriptionPlan, UserSubscription, UserUsage


@dataclass
class UsageRepository:
    session: AsyncSession

    async def budget(self, user_id: UUID, now: datetime, week: date):
        subscription = (
            select(UserSubscription.plan_key, UserSubscription.expires_at, UserSubscription.source)
            .where(
                UserSubscription.user_id == user_id, UserSubscription.expires_at > now
            )
            .subquery()
        )
        return (
            await self.session.execute(
                select(
                    SubscriptionPlan.key,
                    SubscriptionPlan.weekly_budget_usd_nanos,
                    subscription.c.expires_at,
                    subscription.c.source,
                    func.coalesce(UserUsage.cost_usd_nanos, 0).label("used"),
                )
                .select_from(SubscriptionPlan)
                .outerjoin(subscription, true())
                .outerjoin(
                    UserUsage,
                    and_(
                        UserUsage.user_id == user_id,
                        UserUsage.period == "week",
                        UserUsage.starts_on == week,
                    ),
                )
                .where(
                    SubscriptionPlan.key
                    == func.coalesce(subscription.c.plan_key, "free")
                )
            )
        ).one()

    async def days(self, user_id: UUID, first: date, today: date) -> dict[date, int]:
        rows = await self.session.execute(
            select(UserUsage.starts_on, UserUsage.cost_usd_nanos).where(
                UserUsage.user_id == user_id,
                UserUsage.period == "day",
                UserUsage.starts_on.between(first, today),
            )
        )
        return {day: cost for day, cost in rows}

    async def plans(self) -> dict[str, SubscriptionPlan]:
        rows = await self.session.scalars(
            select(SubscriptionPlan).where(SubscriptionPlan.key.in_(("free", "pro")))
        )
        return {plan.key: plan for plan in rows}

    async def cancel(self, user_id: UUID, now: datetime) -> None:
        await self.session.execute(
            update(UserSubscription)
            .where(
                UserSubscription.user_id == user_id,
                UserSubscription.expires_at > now,
                UserSubscription.source == "demo",
            )
            .values(expires_at=now)
        )
