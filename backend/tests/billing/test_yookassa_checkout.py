import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from dishka import Provider, Scope, provide
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container
from tests.support.identity import token
from vibedebate.core.db import transaction
from vibedebate.main import create_app
from vibedebate.models.payment import PaymentReceipt, PaymentTransaction
from vibedebate.models.usage import UserSubscription
from vibedebate.models.user import User
from vibedebate.repositories.usage.payments import PaymentRepository
from vibedebate.services.payments.config import PaymentSettings
from vibedebate.services.payments.dto import (
    Amount,
    CheckoutOrder,
    FiscalReceipt,
    ProviderPayment,
)
from vibedebate.services.payments.exceptions import PaymentProviderError
from vibedebate.services.payments.interfaces import PaymentProvider
from vibedebate.services.payments.service import PaymentService
from vibedebate.services.payments.yookassa import YooKassaProvider


def payment_settings():
    return PaymentSettings(
        yookassa_shop_id="123456",
        yookassa_secret_key="test_integration",
        yookassa_return_origin="http://localhost:5173",
        yookassa_webhook_secret="receipt-tests-webhook-fixture-secret",
        yookassa_receipt_vat_code=1,
    )


@pytest.mark.asyncio
async def test_yookassa_wire_contract():
    payment_id, order_id = uuid4(), uuid4()

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.yookassa.ru"
        assert request.headers["authorization"].startswith("Basic ")
        if request.url.path == "/v3/receipts":
            assert request.url.params["payment_id"] == str(payment_id)
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "rt-123",
                            "type": "payment",
                            "status": "succeeded",
                            "payment_id": str(payment_id),
                        }
                    ]
                },
            )
        if request.method == "GET" and request.url.path == "/v3/payments":
            assert request.url.params["created_at.gte"]
            assert request.url.params["created_at.lte"]
            if request.url.params.get("cursor") == "page-two":
                return httpx.Response(200, json={"items": [
                    {"id": str(payment_id), "metadata": {"order_id": str(order_id)}}
                ]})
            return httpx.Response(200, json={
                "items": [{"id": str(uuid4()), "metadata": {}}],
                "next_cursor": "page-two",
            })
        if request.method == "POST":
            assert str(order_id) == request.headers["idempotence-key"]
            payload = json.loads(request.content)
            assert payload["capture"] is True
            assert payload["receipt"]["customer"]["email"] == "buyer@example.com"
            assert payload["amount"] == {"value": "2.00", "currency": "RUB"}
            assert payload["metadata"] == {"order_id": str(order_id)}
        else:
            assert request.url.path == f"/v3/payments/{payment_id}"
        return httpx.Response(
            200,
            json={
                "id": str(payment_id),
                "recipient": {"account_id": "123456"},
                "test": True,
                "paid": False,
                "status": "pending",
                "amount": {"value": "2.00", "currency": "RUB"},
                "metadata": {"order_id": str(order_id)},
                "confirmation": {
                    "type": "redirect",
                    "confirmation_url": "https://yoomoney.ru/checkout/test",
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        gateway = YooKassaProvider(http, payment_settings())
        response = await gateway.create(
            CheckoutOrder(
                id=order_id,
                amount=Amount(value=2, currency="RUB"),
                return_url="http://localhost:5173",
                receipt={"customer": {"email": "buyer@example.com"}},
            )
        )
        assert response.id == payment_id and response.test
        assert (await gateway.fetch(payment_id)).order_id == order_id
        now = datetime.now(timezone.utc)
        assert (await gateway.find_payment(order_id, now - timedelta(days=1), now)).id == payment_id
        assert await gateway.find_payment(uuid4(), now - timedelta(days=1), now) is None
        assert (await gateway.receipts(payment_id))[0].id == "rt-123"


@pytest.mark.asyncio
async def test_persistent_retry_webhook_single_grant_and_receipt(
    migrate_test_database, monkeypatch
):
    settings = payment_settings()
    gateway = AsyncMock(spec=PaymentProvider)

    class Override(Provider):
        @provide(scope=Scope.APP, override=True)
        def settings(self) -> PaymentSettings:
            return settings

        @provide(scope=Scope.APP, override=True)
        def gateway(self) -> PaymentProvider:
            return gateway

    owner, stranger = str(uuid4()), str(uuid4())
    container, _ = build_debate_test_container(extra_providers=(Override(),))
    factory = await container.get(async_sessionmaker[AsyncSession])
    processor = await container.get(PaymentService)
    auth = {"Authorization": f"Bearer {token(owner)}"}
    other_auth = {"Authorization": f"Bearer {token(stranger)}"}
    now = datetime.now(timezone.utc)
    webhook = (
        "/api/v1/payments/yookassa/webhook/"
        + settings.yookassa_webhook_secret.get_secret_value()
    )
    checkout = "/api/v1/me/subscription/checkout"
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
        ) as api:
            assert (await api.post(checkout, json={}, headers=auth)).status_code == 422
            gateway.create.side_effect = PaymentProviderError
            payload = {"receipt_email": "buyer@example.com"}
            accepted = await api.post(checkout, json=payload, headers=auth)
            assert accepted.status_code == 200 and accepted.json()["status"] == "created"
            assert accepted.json()["retry_at"] and accepted.json()["receipt_status"] == "pending"
            first = gateway.create.await_args.args[0]
            assert first.receipt["items"][0]["measure"] == "piece"
            repeated = await api.post(checkout, json=payload, headers=auth)
            assert repeated.json()["id"] == str(first.id) and gateway.create.await_count == 1
            payment_id = uuid4()
            remote = ProviderPayment(
                id=payment_id,
                order_id=first.id,
                shop_id=settings.yookassa_shop_id,
                test=True,
                paid=False,
                amount=first.amount,
                status="pending",
                confirmation_url="https://yoomoney.ru/checkout/example",
            )
            gateway.create.side_effect = None
            gateway.create.return_value = remote
            processor = PaymentService(PaymentRepository(factory), gateway, settings, factory)
            order = await processor.repository.claim_due(
                now + timedelta(minutes=2), settings.yookassa_shop_id, 30, 1200
            )
            assert order.id == first.id and order.attempts == 1
            await processor._reconcile(order)
            assert gateway.create.await_args.args[0] == first
            async with transaction(factory) as session:
                current = await session.get_one(PaymentTransaction, first.id)
                assert (
                    current.provider_id == payment_id and current.receipt_data is None
                )
            gateway.fetch.return_value = remote
            report = (await api.get("/api/v1/me/usage", headers=auth)).json()
            assert (
                report["plan"] == "free" and report["pro_checkout"]["receipt_required"]
            )
            status_path = f"/api/v1/me/subscription/payments/{first.id}"
            assert (await api.get(status_path, headers=other_auth)).status_code == 404
            repeated = await api.post(checkout, json=payload, headers=auth)
            assert repeated.json()["id"] == str(first.id)
            assert gateway.create.await_count == 2
            notification = {
                "event": "payment.succeeded",
                "object": {
                    "id": str(payment_id),
                    "metadata": {"order_id": str(first.id)},
                },
            }
            assert (
                await api.post(webhook + "bad", json=notification)
            ).status_code == 404
            gateway.fetch.return_value = remote.model_copy(
                update={"status": "succeeded", "paid": True, "test": False}
            )
            assert (await api.post(webhook, json=notification)).status_code == 502
            gateway.fetch.return_value = remote.model_copy(
                update={
                    "status": "succeeded",
                    "paid": True,
                    "amount": Amount(value=3, currency="RUB"),
                }
            )
            assert (await api.post(webhook, json=notification)).status_code == 502
            gateway.fetch.return_value = remote.model_copy(
                update={"status": "succeeded", "paid": True}
            )
            grant = PaymentRepository._grant_pro

            async def fail_before_commit(session, payment, settled_at):
                await grant(session, payment, settled_at)
                raise PaymentProviderError()

            with monkeypatch.context() as patch:
                patch.setattr(PaymentRepository, "_grant_pro", staticmethod(fail_before_commit))
                assert (await api.post(webhook, json=notification)).status_code == 502
            assert (await processor.repository.find(first.id)).status == "pending"
            assert (await api.get("/api/v1/me/usage", headers=auth)).json()["plan"] == "free"
            replies = await asyncio.gather(
                api.post(webhook, json=notification),
                api.post(webhook, json=notification),
            )
            assert all(reply.status_code == 200 for reply in replies)
            assert (await api.get(status_path, headers=auth)).json()[
                "status"
            ] == "succeeded"
            active = (await api.get("/api/v1/me/usage", headers=auth)).json()
            assert active["plan"] == "pro" and not active["can_cancel_demo"]
            expiry = datetime.fromisoformat(active["expires_at"])
            assert timedelta(days=27) < expiry - now < timedelta(days=32)
            assert (
                await api.post(checkout, json=payload, headers=auth)
            ).status_code == 409
            assert (
                await api.delete("/api/v1/me/subscription", headers=auth)
            ).status_code == 204
            assert (await api.get("/api/v1/me/usage", headers=auth)).json()[
                "expires_at"
            ] == active["expires_at"]
            gateway.receipts.side_effect = PaymentProviderError
            order = await processor.repository.claim_due(
                now + timedelta(minutes=3), settings.yookassa_shop_id, 30, 1200
            )
            await processor._reconcile(order)
            async with transaction(factory) as session:
                order = await session.get_one(PaymentTransaction, first.id)
                assert order.status == "succeeded" and order.receipt_status == "pending"
                assert order.next_attempt_at is not None
                order.settled_at = now - timedelta(days=4)
            order = await processor.repository.claim_due(
                now + timedelta(minutes=4), settings.yookassa_shop_id, 30, 1200
            )
            await processor._reconcile(order)
            async with transaction(factory) as session:
                order = await session.get_one(PaymentTransaction, first.id)
                assert order.receipt_status == "review_required" and order.next_attempt_at is not None
            gateway.receipts.side_effect = None
            gateway.receipts.return_value = [
                FiscalReceipt(
                    id="rt-test",
                    payment_id=payment_id,
                    type="payment",
                    status="succeeded",
                    fiscal_document_number="75",
                    fiscal_storage_number="123",
                    fiscal_attribute="456",
                    registered_at=now,
                )
            ]
            order = await processor.repository.claim_due(
                now + timedelta(minutes=6), settings.yookassa_shop_id, 30, 1200
            )
            assert order.status == "succeeded"
            await processor._reconcile(order)
            async with transaction(factory) as session:
                receipt = await session.get_one(PaymentReceipt, "rt-test")
                assert receipt.fiscal_data["fiscal_document_number"] == "75"
                assert "email" not in str(receipt.fiscal_data)
                order = await session.get_one(PaymentTransaction, first.id)
                assert order.next_attempt_at is None and order.receipt_status == "succeeded"
            gateway.create.side_effect = PaymentProviderError
            accepted = await api.post(checkout, json=payload, headers=other_auth)
            assert accepted.status_code == 200 and accepted.json()["status"] == "created"
            old_order_id = gateway.create.await_args.args[0].id
            async with transaction(factory) as session:
                old_order = await session.get_one(PaymentTransaction, old_order_id)
                old_order.created_at = now - timedelta(days=1, hours=1)
                old_order.next_attempt_at = now
            old = await processor.repository.claim_due(
                now, settings.yookassa_shop_id, 30, 1200
            )
            assert old.id == old_order_id and old.next_attempt_at > now
            assert old.receipt_data is None
            create_calls = gateway.create.await_count
            gateway.find_payment.return_value = None
            await processor._reconcile(old)
            assert (await processor.repository.find(old.id)).status == "created"
            gateway.find_payment.return_value = remote.model_copy(update={
                "id": uuid4(), "order_id": old.id, "status": "succeeded", "paid": True,
            })
            old = await processor.repository.claim_due(
                now + timedelta(minutes=1), settings.yookassa_shop_id, 30, 1200
            )
            await processor._reconcile(old)
            assert gateway.create.await_count == create_calls
            assert (await processor.repository.find(old.id)).status == "succeeded"
            recovered = (await api.get("/api/v1/me/usage", headers=other_auth)).json()
            assert recovered["plan"] == "pro"
            old = await processor.repository.claim_due(
                now + timedelta(minutes=2), settings.yookassa_shop_id, 30, 1200
            )
            gateway.receipts.return_value = [
                FiscalReceipt(id="rt-canceled", type="payment", status="canceled")
            ]
            await processor._reconcile(old)
            failed_receipt = await processor.repository.find(old.id)
            assert failed_receipt.receipt_status == "canceled"
            assert failed_receipt.status == "succeeded" and failed_receipt.next_attempt_at is None
    finally:
        async with transaction(factory) as session:
            users = select(User.id).where(User.keycloak_sub.in_((owner, stranger)))
            orders = select(PaymentTransaction.id).where(
                PaymentTransaction.user_id.in_(users)
            )
            await session.execute(
                delete(PaymentReceipt).where(PaymentReceipt.payment_id.in_(orders))
            )
            await session.execute(
                delete(PaymentTransaction).where(PaymentTransaction.user_id.in_(users))
            )
            await session.execute(
                delete(UserSubscription).where(UserSubscription.user_id.in_(users))
            )
            await session.execute(delete(User).where(User.id.in_(users)))
        await container.close()
