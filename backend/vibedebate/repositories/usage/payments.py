from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.core.db import transaction
from vibedebate.models.payment import PaymentReceipt, PaymentTransaction
from vibedebate.models.usage import SubscriptionPlan, UserSubscription
from vibedebate.models.user import User
from vibedebate.services.payments.config import POST_RETRY_WINDOW
from vibedebate.services.payments.dto import FiscalReceipt, ProviderPayment
from vibedebate.services.payments.exceptions import (
    CheckoutUnavailableError,
    PaymentNotFoundError,
    PaymentProviderError,
    SubscriptionAlreadyActiveError,
)

OPEN_STATUSES = ("created", "pending")


@dataclass(frozen=True)
class PaymentRepository:
    factory: async_sessionmaker[AsyncSession]

    async def reserve(
        self,
        user_id: UUID,
        now: datetime,
        shop_id: str,
        amount: Decimal,
        return_origin: str,
        receipt: dict | None,
        retry_delay: timedelta,
    ) -> tuple[PaymentTransaction, bool]:
        async with transaction(self.factory) as session:
            await self._lock_owner(session, user_id)
            existing = await session.scalar(
                select(PaymentTransaction).where(
                    PaymentTransaction.user_id == user_id,
                    PaymentTransaction.status.in_(OPEN_STATUSES),
                )
            )
            if existing is not None:
                return existing, False
            subscription = await session.get(UserSubscription, user_id)
            if subscription and subscription.expires_at > now:
                raise SubscriptionAlreadyActiveError()
            plan = await session.get_one(SubscriptionPlan, "pro")
            if not plan.duration_months:
                raise CheckoutUnavailableError()
            order_id = uuid4()
            order = PaymentTransaction(
                id=order_id,
                user_id=user_id,
                shop_id=shop_id,
                amount=amount,
                duration_months=plan.duration_months,
                created_at=now,
                return_url=f"{return_origin.rstrip('/')}/payments/return?payment={order_id}",
                status="created",
                next_attempt_at=now + retry_delay,
                receipt_expected=receipt is not None,
                receipt_status="pending" if receipt is not None else None,
                receipt_data=receipt,
            )
            session.add(order)
            return order, True

    async def find(self, order_id: UUID) -> PaymentTransaction | None:
        async with transaction(self.factory) as session:
            return await session.get(PaymentTransaction, order_id)

    async def apply(
        self,
        order: PaymentTransaction,
        payment: ProviderPayment,
        now: datetime,
    ) -> PaymentTransaction:
        async with transaction(self.factory) as session:
            await self._lock_owner(session, order.user_id)
            current = await session.get_one(
                PaymentTransaction, order.id, with_for_update=True
            )
            if current.provider_id not in (None, payment.id):
                raise PaymentProviderError()
            if current.status not in OPEN_STATUSES:
                return current

            current.provider_id = payment.id
            current.receipt_data = None
            if payment.confirmation_url:
                current.confirmation_url = str(payment.confirmation_url)
            if payment.status == "succeeded":
                await self._grant_pro(session, current, now)
            if payment.status in ("succeeded", "canceled"):
                current.status = payment.status
                current.confirmation_url = None
                current.settled_at = now
                current.attempts = 0
                if current.status == "canceled":
                    current.receipt_status = None
                current.next_attempt_at = (
                    now
                    if current.receipt_expected and current.status == "succeeded"
                    else None
                )
            else:
                current.status = "pending"
            return current

    async def claim_due(
        self,
        now: datetime,
        shop_id: str,
        initial_delay: int,
        max_delay: int,
    ) -> PaymentTransaction | None:
        async with transaction(self.factory) as session:
            order = await session.scalar(
                select(PaymentTransaction)
                .where(
                    PaymentTransaction.shop_id == shop_id,
                    PaymentTransaction.next_attempt_at <= now,
                )
                .order_by(PaymentTransaction.next_attempt_at, PaymentTransaction.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if order is not None:
                if (
                    order.provider_id is None
                    and order.created_at + POST_RETRY_WINDOW <= now
                ):
                    order.receipt_data = None
                delay = min(max_delay, initial_delay * 2 ** min(order.attempts, 24))
                order.next_attempt_at = now + timedelta(seconds=delay)
                order.attempts = min(order.attempts + 1, 25)
            return order

    async def save_receipts(
        self, order: PaymentTransaction, receipts: list[FiscalReceipt], *, overdue: bool
    ) -> str | None:
        async with transaction(self.factory) as session:
            current = await session.get_one(
                PaymentTransaction, order.id, with_for_update=True
            )
            for receipt in receipts:
                write = insert(PaymentReceipt).values(
                    id=receipt.id,
                    payment_id=order.id,
                    status=receipt.status,
                    registered_at=receipt.registered_at,
                    fiscal_data=receipt.model_dump(
                        mode="json",
                        exclude={"id", "status", "registered_at"},
                        exclude_none=True,
                    ),
                )
                await session.execute(
                    write.on_conflict_do_update(
                        index_elements=[PaymentReceipt.id],
                        set_={
                            "status": write.excluded.status,
                            "registered_at": write.excluded.registered_at,
                            "fiscal_data": write.excluded.fiscal_data,
                        },
                        where=(PaymentReceipt.payment_id == order.id)
                        & (PaymentReceipt.status == "pending"),
                    )
                )
            states = set(
                await session.scalars(
                    select(PaymentReceipt.status).where(
                        PaymentReceipt.payment_id == order.id,
                        PaymentReceipt.fiscal_data["type"].astext == "payment",
                    )
                )
            )
            previous = current.receipt_status
            if "succeeded" in states:
                current.receipt_status = "succeeded"
            elif states == {"canceled"}:
                current.receipt_status = "canceled"
            elif overdue:
                current.receipt_status = "review_required"
            if current.receipt_status in ("succeeded", "canceled"):
                current.next_attempt_at = None
            return current.receipt_status if current.receipt_status != previous else None

    @staticmethod
    async def _lock_owner(session: AsyncSession, user_id: UUID) -> None:
        owner = await session.scalar(
            select(User.id).where(User.id == user_id).with_for_update()
        )
        if owner is None:
            raise PaymentNotFoundError()

    @staticmethod
    async def _grant_pro(
        session: AsyncSession, payment: PaymentTransaction, now: datetime
    ) -> None:
        duration = func.make_interval(0, payment.duration_months)
        purchase = insert(UserSubscription).values(
            user_id=payment.user_id,
            plan_key="pro",
            source="yookassa",
            started_at=now,
            expires_at=now + duration,
        )
        await session.execute(
            purchase.on_conflict_do_update(
                index_elements=[UserSubscription.user_id],
                set_={
                    "plan_key": purchase.excluded.plan_key,
                    "source": purchase.excluded.source,
                    "started_at": now,
                    "expires_at": func.greatest(UserSubscription.expires_at, now)
                    + duration,
                },
            )
        )
