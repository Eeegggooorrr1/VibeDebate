from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import httpx
from pydantic import BaseModel, HttpUrl, ValidationError

from .config import PaymentSettings
from .dto import Amount, CheckoutOrder, FiscalReceipt, ProviderPayment
from .exceptions import (
    CheckoutReviewRequiredError,
    CheckoutUnavailableError,
    PaymentProviderError,
)


class YooKassaMetadata(BaseModel):
    order_id: UUID


class YooKassaRecipient(BaseModel):
    account_id: str


class YooKassaConfirmation(BaseModel):
    confirmation_url: HttpUrl | None = None


class YooKassaPayment(BaseModel):
    id: UUID
    metadata: YooKassaMetadata
    recipient: YooKassaRecipient
    status: str
    paid: bool
    test: bool
    amount: Amount
    confirmation: YooKassaConfirmation | None = None


class YooKassaReceiptPage(BaseModel):
    items: list[FiscalReceipt]
    next_cursor: str | None = None


class YooKassaListedPayment(BaseModel):
    id: UUID
    metadata: dict[str, str] | None = None


class YooKassaPaymentPage(BaseModel):
    items: list[YooKassaListedPayment]
    next_cursor: str | None = None


@dataclass(frozen=True)
class YooKassaProvider:
    client: httpx.AsyncClient
    settings: PaymentSettings

    async def create(self, order: CheckoutOrder) -> ProviderPayment:
        body = {
            "amount": {
                "value": f"{order.amount.value:.2f}",
                "currency": order.amount.currency,
            },
            "capture": True,
            "confirmation": {"type": "redirect", "return_url": order.return_url},
            "description": "VibeDebate Pro (тестовый платёж)",
            "metadata": {"order_id": str(order.id)},
        }
        if order.receipt:
            body["receipt"] = order.receipt
        response = await self._request(
            "POST",
            "/payments",
            headers={"Idempotence-Key": str(order.id)},
            json=body,
        )
        return self._payment(response)

    async def fetch(self, payment_id: UUID) -> ProviderPayment:
        return self._payment(await self._request("GET", f"/payments/{payment_id}"))

    async def find_payment(
        self, order_id: UUID, created_from: datetime, created_to: datetime
    ) -> ProviderPayment | None:
        params = {
            "created_at.gte": created_from.isoformat(),
            "created_at.lte": created_to.isoformat(),
            "limit": "100",
        }
        match = None
        seen: set[str] = set()
        while True:
            response = await self._request("GET", "/payments", params=params)
            try:
                page = YooKassaPaymentPage.model_validate_json(response.content)
            except ValidationError:
                raise PaymentProviderError() from None

            for payment in page.items:
                if (payment.metadata or {}).get("order_id") != str(order_id):
                    continue
                if match is not None and match != payment.id:
                    raise CheckoutReviewRequiredError()
                match = payment.id

            cursor = page.next_cursor
            if not cursor:
                return await self.fetch(match) if match is not None else None
            if cursor in seen:
                raise PaymentProviderError()
            seen.add(cursor)
            params["cursor"] = cursor

    async def receipts(self, payment_id: UUID) -> list[FiscalReceipt]:
        params = {"payment_id": str(payment_id)}
        receipts: list[FiscalReceipt] = []
        seen: set[str] = set()
        while True:
            response = await self._request("GET", "/receipts", params=params)
            try:
                page = YooKassaReceiptPage.model_validate_json(response.content)
            except ValidationError:
                raise PaymentProviderError() from None
            receipts.extend(page.items)
            cursor = page.next_cursor
            if not cursor:
                return receipts
            if cursor in seen:
                raise PaymentProviderError()
            seen.add(cursor)
            params["cursor"] = cursor

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        shop = self.settings.yookassa_shop_id
        secret = self.settings.yookassa_secret_key
        if not shop or not secret:
            raise CheckoutUnavailableError()

        try:
            response = await self.client.request(
                method,
                f"https://api.yookassa.ru/v3{path}",
                auth=httpx.BasicAuth(shop, secret.get_secret_value()),
                timeout=self.settings.yookassa_timeout_seconds,
                follow_redirects=False,
                **kwargs,
            )
            response.raise_for_status()
            return response
        except httpx.HTTPError:
            raise PaymentProviderError() from None

    @staticmethod
    def _payment(response: httpx.Response) -> ProviderPayment:
        try:
            payment = YooKassaPayment.model_validate_json(response.content)
            url = (
                payment.confirmation.confirmation_url if payment.confirmation else None
            )
            if url and (url.scheme != "https" or url.username or url.password):
                raise PaymentProviderError()
            return ProviderPayment(
                id=payment.id,
                order_id=payment.metadata.order_id,
                shop_id=payment.recipient.account_id,
                test=payment.test,
                paid=payment.paid,
                amount=payment.amount,
                status=payment.status,
                confirmation_url=url,
            )
        except ValidationError:
            raise PaymentProviderError() from None
