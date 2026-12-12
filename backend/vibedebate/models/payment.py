from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from vibedebate.models.base import Base, Entity


class PaymentTransaction(Base, Entity):
    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('created', 'pending', 'succeeded', 'canceled')", name="status"
        ),
        CheckConstraint("amount > 0 AND duration_months > 0", name="positive_order"),
        Index(
            "uq_payment_transactions_open_user",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('created', 'pending')"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    shop_id: Mapped[str] = mapped_column(String(32))
    provider_id: Mapped[UUID | None] = mapped_column(unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_months: Mapped[int]
    return_url: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    confirmation_url: Mapped[str | None] = mapped_column(Text)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    attempts: Mapped[int] = mapped_column(default=0)
    receipt_expected: Mapped[bool]
    receipt_status: Mapped[str | None] = mapped_column(String(20))
    receipt_data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


class PaymentReceipt(Base):
    __tablename__ = "payment_receipts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_transactions.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(16))
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fiscal_data: Mapped[dict] = mapped_column(JSONB)
