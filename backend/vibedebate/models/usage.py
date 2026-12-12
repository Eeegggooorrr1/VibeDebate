from datetime import date, datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from vibedebate.models.base import Base


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"
    __table_args__ = (
        CheckConstraint("weekly_tokens > 0", name="weekly_tokens_positive"),
        CheckConstraint("weekly_budget_usd_nanos > 0", name="weekly_budget_positive"),
        CheckConstraint("duration_months > 0", name="duration_positive"),
    )

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    weekly_tokens: Mapped[int] = mapped_column(BigInteger)
    weekly_budget_usd_nanos: Mapped[int] = mapped_column(BigInteger)
    duration_months: Mapped[int | None]


class UserSubscription(Base):
    __tablename__ = "user_subscriptions"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    plan_key: Mapped[str] = mapped_column(ForeignKey("subscription_plans.key"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(16), server_default="demo")


class UserUsage(Base):
    __tablename__ = "user_usage"
    __table_args__ = (
        CheckConstraint("period IN ('day', 'week')", name="period"),
        CheckConstraint("tokens >= 0", name="nonnegative"),
        CheckConstraint("cost_usd_nanos >= 0", name="cost_nonnegative"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    period: Mapped[str] = mapped_column(String(8), primary_key=True)
    starts_on: Mapped[date] = mapped_column(primary_key=True)
    tokens: Mapped[int] = mapped_column(BigInteger)
    cost_usd_nanos: Mapped[int] = mapped_column(BigInteger, server_default="0")
