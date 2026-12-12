from typing import Annotated
from uuid import UUID

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Path, Response
from pydantic import BaseModel, EmailStr

from vibedebate.core.auth.annotations import AuthenticatedUser
from vibedebate.services.payments.dto import CheckoutStatus
from vibedebate.services.payments.service import PaymentService

router = APIRouter(prefix="/api/v1", route_class=DishkaRoute, tags=["payments"])


class CheckoutRequest(BaseModel):
    receipt_email: EmailStr | None = None


class PaymentMetadata(BaseModel):
    order_id: UUID | None = None


class NotificationObject(BaseModel):
    id: UUID
    metadata: PaymentMetadata | None = None


class PaymentNotification(BaseModel):
    event: str
    object: NotificationObject


@router.post("/me/subscription/checkout")
async def checkout(
    payload: CheckoutRequest,
    user: AuthenticatedUser,
    service: FromDishka[PaymentService],
) -> CheckoutStatus:
    return await service.start(user, payload.receipt_email)


@router.get("/me/subscription/payments/{order_id}")
async def payment_status(
    order_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[PaymentService],
) -> CheckoutStatus:
    return await service.status(user, order_id)


@router.post("/payments/yookassa/webhook/{secret}", include_in_schema=False)
async def notification(
    secret: Annotated[str, Path(max_length=128)],
    payload: PaymentNotification,
    service: FromDishka[PaymentService],
) -> Response:
    service.authorize_webhook(secret)
    if (
        payload.event in ("payment.succeeded", "payment.canceled")
        and payload.object.metadata
    ):
        if order_id := payload.object.metadata.order_id:
            await service.notify(order_id, payload.object.id)
    return Response(status_code=200)
