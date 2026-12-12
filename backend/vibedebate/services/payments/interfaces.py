from datetime import datetime
from typing import Protocol
from uuid import UUID

from .dto import CheckoutOrder, FiscalReceipt, ProviderPayment


class PaymentProvider(Protocol):
    async def create(self, order: CheckoutOrder) -> ProviderPayment: ...

    async def fetch(self, payment_id: UUID) -> ProviderPayment: ...

    async def find_payment(
        self, order_id: UUID, created_from: datetime, created_to: datetime
    ) -> ProviderPayment | None: ...

    async def receipts(self, payment_id: UUID) -> list[FiscalReceipt]: ...
