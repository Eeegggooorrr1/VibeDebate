from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import and_, func, select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.usage import SubscriptionPlan, UserSubscription, UserUsage


@dataclass
class UsageRepository:
    session: AsyncSession

    async def budget(self, user_id: UUID, now: datetime, week: date):
        subscription = (
            select(UserSubscription.plan_key, UserSubscription.expires_at)
            .where(
                UserSubscription.user_id == user_id, UserSubscription.expires_at > now
            )
            .subquery()
        )
        return (
            await self.session.execute(
                select(
                    SubscriptionPlan.key,
                    SubscriptionPlan.weekly_tokens,
                    subscription.c.expires_at,
                    func.coalesce(UserUsage.tokens, 0).label("used"),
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
            select(UserUsage.starts_on, UserUsage.tokens).where(
                UserUsage.user_id == user_id,
                UserUsage.period == "day",
                UserUsage.starts_on.between(first, today),
            )
        )
        return {day: tokens for day, tokens in rows}

    async def activate_pro(self, user_id: UUID, now: datetime) -> None:
        plan = await self.session.get_one(SubscriptionPlan, "pro")
        subscription = insert(UserSubscription).values(
            user_id=user_id,
            plan_key=plan.key,
            started_at=now,
            expires_at=now + func.make_interval(0, plan.duration_months),
        )
        await self.session.execute(
            subscription.on_conflict_do_update(
                index_elements=[UserSubscription.user_id],
                set_={
                    "plan_key": subscription.excluded.plan_key,
                    "started_at": subscription.excluded.started_at,
                    "expires_at": subscription.excluded.expires_at,
                },
                where=UserSubscription.expires_at <= now,
            )
        )

    async def cancel(self, user_id: UUID, now: datetime) -> None:
        await self.session.execute(
            update(UserSubscription)
            .where(
                UserSubscription.user_id == user_id, UserSubscription.expires_at > now
            )
            .values(expires_at=now)
        )
