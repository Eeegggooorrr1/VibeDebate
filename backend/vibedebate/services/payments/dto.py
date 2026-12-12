from decimal import Decimal
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, HttpUrl


ReceiptStatus = Literal["pending", "succeeded", "canceled", "review_required"]


class Amount(BaseModel):
    value: Decimal
    currency: Literal["RUB"]


class PaymentQuote(Amount):
    duration_months: int
    receipt_required: bool


class CheckoutOrder(BaseModel):
    id: UUID
    amount: Amount
    return_url: str
    receipt: dict | None = None


class ProviderPayment(BaseModel):
    id: UUID
    order_id: UUID
    shop_id: str
    test: bool
    paid: bool
    amount: Amount
    status: Literal["pending", "waiting_for_capture", "succeeded", "canceled"]
    confirmation_url: HttpUrl | None = None


class CheckoutStatus(BaseModel):
    id: UUID
    status: Literal["created", "pending", "succeeded", "canceled"]
    confirmation_url: HttpUrl | None = None
    receipt_status: ReceiptStatus | None = None
    retry_at: datetime | None = None


class FiscalItem(BaseModel):
    description: str
    quantity: Decimal
    amount: Amount
    vat_code: int
    payment_subject: str | None = None
    payment_mode: str | None = None
    measure: str | None = None


class FiscalReceipt(BaseModel):
    id: str
    payment_id: UUID | None = None
    type: Literal["payment", "refund"]
    status: Literal["pending", "succeeded", "canceled"]
    registered_at: datetime | None = None
    fiscal_document_number: str | None = None
    fiscal_storage_number: str | None = None
    fiscal_attribute: str | None = None
    fiscal_provider_id: str | None = None
    tax_system_code: int | None = None
    fiscalization_error_code: str | None = None
    items: list[FiscalItem] | None = None
