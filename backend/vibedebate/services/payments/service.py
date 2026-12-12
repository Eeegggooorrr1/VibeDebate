import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from secrets import compare_digest
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.core.db import transaction
from vibedebate.core.exceptions import UnprocessableEntityError
from vibedebate.models.payment import PaymentTransaction
from vibedebate.models.enums import UserStatus
from vibedebate.repositories.accounts.user import UserRepository
from vibedebate.repositories.usage.payments import (
    OPEN_STATUSES,
    PaymentRepository,
)
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.services.user.exceptions import UserBlockedError, UserDeletedError

from .config import POST_RETRY_WINDOW, PaymentSettings
from .dto import Amount, CheckoutOrder, CheckoutStatus, FiscalReceipt, ProviderPayment
from .exceptions import (
    CheckoutReviewRequiredError,
    CheckoutUnavailableError,
    PaymentNotFoundError,
    PaymentProviderError,
)
from .interfaces import PaymentProvider

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaymentService:
    repository: PaymentRepository
    gateway: PaymentProvider
    settings: PaymentSettings
    factory: async_sessionmaker[AsyncSession]

    async def start(
        self, current: CurrentUser, receipt_email: str | None
    ) -> CheckoutStatus:
        shop = self.settings.yookassa_shop_id
        origin = self.settings.yookassa_return_origin
        if not shop or not origin:
            raise CheckoutUnavailableError()
        receipt = self._receipt(receipt_email)
        order, created = await self.repository.reserve(
            await self._user_id(current),
            datetime.now(timezone.utc),
            shop,
            self.settings.yookassa_test_price_rub,
            origin,
            receipt,
            timedelta(
                seconds=max(
                    self.settings.payment_retry_initial_seconds,
                    self.settings.yookassa_timeout_seconds,
                )
            ),
        )
        if order.shop_id != shop:
            raise CheckoutReviewRequiredError()
        if created:
            try:
                order = await self._sync(order)
            except PaymentProviderError:
                logger.warning("Provider sync will retry for order %s", order.id)
                order = await self.repository.find(order.id) or order
        return self._status(order)

    async def status(self, current: CurrentUser, order_id: UUID) -> CheckoutStatus:
        user_id = await self._user_id(current)
        order = await self.repository.find(order_id)
        if order is None or order.user_id != user_id:
            raise PaymentNotFoundError()
        if order.status in OPEN_STATUSES and order.provider_id:
            order = await self._sync(order)
        return self._status(order)

    def authorize_webhook(self, secret: str) -> None:
        configured = self.settings.yookassa_webhook_secret
        if (
            not self.settings.enabled
            or not configured
            or not compare_digest(
                secret.encode(), configured.get_secret_value().encode()
            )
        ):
            raise PaymentNotFoundError()

    async def notify(self, order_id: UUID, payment_id: UUID) -> None:
        order = await self.repository.find(order_id)
        if (
            order is None
            or order.status not in OPEN_STATUSES
            or order.shop_id != self.settings.yookassa_shop_id
            or order.provider_id not in (None, payment_id)
        ):
            return
        await self._apply(
            order, await self.gateway.fetch(payment_id), expected_id=payment_id
        )

    async def reconcile_pending(self) -> None:
        shop = self.settings.yookassa_shop_id
        if not shop:
            return
        while True:
            try:
                order = await self.repository.claim_due(
                    datetime.now(timezone.utc),
                    shop,
                    self.settings.payment_retry_initial_seconds,
                    self.settings.payment_retry_max_seconds,
                )
                if order is not None:
                    await self._reconcile(order)
                    continue
            except Exception:
                logger.exception("Could not run payment reconciliation")
            await asyncio.sleep(self.settings.payment_reconcile_interval_seconds)

    async def _reconcile(self, order: PaymentTransaction) -> None:
        try:
            if order.status in OPEN_STATUSES:
                await self._sync(order)
            elif order.receipt_expected and order.provider_id:
                await self._sync_receipts(order, order.provider_id)
        except CheckoutReviewRequiredError:
            logger.error("Order %s needs manual reconciliation", order.id)
        except PaymentProviderError:
            logger.warning("Provider sync will retry for order %s", order.id)

    async def _sync_receipts(self, order: PaymentTransaction, provider_id: UUID) -> None:
        overdue = (
            order.settled_at is not None
            and datetime.now(timezone.utc) - order.settled_at
            >= timedelta(hours=self.settings.payment_receipt_review_after_hours)
        )
        try:
            receipts = await self.gateway.receipts(provider_id)
            if any(
                receipt.payment_id not in (None, provider_id)
                for receipt in receipts
            ):
                raise PaymentProviderError()
        except PaymentProviderError:
            if overdue:
                await self._record_receipts(order, [], overdue=True)
            raise

        await self._record_receipts(order, receipts, overdue=overdue)

    async def _record_receipts(
        self, order: PaymentTransaction, receipts: list[FiscalReceipt], *, overdue: bool
    ) -> None:
        state = await self.repository.save_receipts(order, receipts, overdue=overdue)
        if state in ("canceled", "review_required"):
            logger.error("Fiscal receipt needs review for order %s (%s)", order.id, state)

    async def _sync(self, order: PaymentTransaction) -> PaymentTransaction:
        if order.shop_id != self.settings.yookassa_shop_id:
            raise CheckoutReviewRequiredError()
        if order.provider_id is not None:
            payment = await self.gateway.fetch(order.provider_id)
        elif order.created_at + POST_RETRY_WINDOW <= datetime.now(timezone.utc):
            payment = await self.gateway.find_payment(
                order.id,
                order.created_at - timedelta(minutes=5),
                order.created_at + POST_RETRY_WINDOW + timedelta(hours=1),
            )
            if payment is None:
                raise CheckoutReviewRequiredError()
        else:
            payment = await self.gateway.create(
                CheckoutOrder(
                    id=order.id,
                    amount=Amount(value=order.amount, currency="RUB"),
                    return_url=order.return_url,
                    receipt=order.receipt_data,
                )
            )
        return await self._apply(order, payment, expected_id=order.provider_id)

    async def _apply(
        self,
        order: PaymentTransaction,
        payment: ProviderPayment,
        *,
        expected_id: UUID | None,
    ) -> PaymentTransaction:
        if (
            payment.order_id != order.id
            or payment.shop_id != order.shop_id
            or not payment.test
            or payment.amount.value != order.amount
            or (expected_id is not None and payment.id != expected_id)
            or (payment.status == "succeeded" and not payment.paid)
        ):
            raise PaymentProviderError()
        return await self.repository.apply(order, payment, datetime.now(timezone.utc))

    async def _user_id(self, current: CurrentUser) -> UUID:
        async with transaction(self.factory) as session:
            user = await UserRepository(session).get_or_create_user(
                current.subject, current.display_name
            )
            if user.status == UserStatus.DELETED:
                raise UserDeletedError()
            if user.status == UserStatus.BANNED:
                raise UserBlockedError()
            return user.id

    def _receipt(self, email: str | None) -> dict | None:
        vat_code = self.settings.yookassa_receipt_vat_code
        if vat_code is None:
            return None
        if not email:
            raise UnprocessableEntityError(
                code="receipt_email_required", message="Receipt email is required"
            )
        receipt = {
            "customer": {"email": email},
            "items": [
                {
                    "description": "Доступ к VibeDebate Pro",
                    "quantity": 1,
                    "amount": {
                        "value": f"{self.settings.yookassa_test_price_rub:.2f}",
                        "currency": "RUB",
                    },
                    "vat_code": vat_code,
                    "payment_mode": "full_payment",
                    "payment_subject": "service",
                    "measure": "piece",
                }
            ],
            "internet": "true",
        }
        if self.settings.yookassa_receipt_tax_system_code is not None:
            receipt["tax_system_code"] = self.settings.yookassa_receipt_tax_system_code
        return receipt

    @staticmethod
    def _status(order: PaymentTransaction) -> CheckoutStatus:
        return CheckoutStatus(
            id=order.id,
            status=order.status,
            confirmation_url=order.confirmation_url,
            receipt_status=order.receipt_status,
            retry_at=order.next_attempt_at if order.status == "created" else None,
        )
