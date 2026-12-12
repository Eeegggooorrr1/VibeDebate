import time
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from dishka import Provider, Scope, make_async_container, provide
from dishka.integrations.fastapi import FastapiProvider
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.identity import PUBLIC, SETTINGS, token
from vibedebate.core.config import DatabaseSettings, SeedSettings, UserSettings
from vibedebate.core.db import transaction
from vibedebate.core.di.container import (
    ApplicationProvider,
    AuthenticationProvider,
    InfrastructureProvider,
)
from vibedebate.main import create_app
from vibedebate.models.analysis import LLMUsageEvent
from vibedebate.models.user import AdminAuditLog, User
from vibedebate.services.user.keycloak import KeycloakUserClient
from vibedebate.services.user.tokens import TokenVerifier


@pytest.mark.asyncio
async def test_monitoring_filters_totals_signals_and_moderation(migrate_test_database):
    changes = []

    class KeycloakDouble:
        async def set_user_blocked(self, subject, *, blocked):
            changes.append((subject, blocked))

    class TestConfig(Provider):
        @provide(scope=Scope.APP)
        def database(self) -> DatabaseSettings:
            return DatabaseSettings(postgres_db="vibedebate_test")

        @provide(scope=Scope.APP)
        def user(self) -> UserSettings:
            return SETTINGS

        @provide(scope=Scope.APP)
        def seed(self) -> SeedSettings:
            return SeedSettings()

        @provide(scope=Scope.APP, override=True)
        def verifier(self, client: httpx.AsyncClient) -> TokenVerifier:
            verifier = TokenVerifier(SETTINGS, client)
            verifier.keys = [PUBLIC]
            verifier.expires_at = time.monotonic() + 1_000
            return verifier

        @provide(scope=Scope.APP, override=True)
        def identity(self) -> KeycloakUserClient:
            return KeycloakDouble()

    container = make_async_container(
        InfrastructureProvider(),
        ApplicationProvider(),
        AuthenticationProvider(),
        FastapiProvider(),
        TestConfig(),
    )
    actor, target, idle = [str(uuid4()) for _ in range(3)]
    start = datetime(2007, 4, 15, 0, 0, tzinfo=timezone.utc)
    following = datetime(2007, 4, 16, 0, 0, tzinfo=timezone.utc)
    factory = await container.get(async_sessionmaker[AsyncSession])
    try:
        async with transaction(factory) as session:
            owner = User(
                keycloak_sub=target, display_name="Monitoring test", created_at=start
            )
            other = User(keycloak_sub=idle, display_name="Idle test", created_at=start)
            session.add_all([owner, other])
            await session.flush()
            user_id = owner.id
            for instant, status in [
                (start, "completed"),
                *[(start, "blocked")] * 3,
                (following, "failed"),
            ]:
                session.add(
                    LLMUsageEvent(
                        user_id=user_id,
                        created_at=instant,
                        operation_type="opponent_reply",
                        provider="test",
                        model="test-model",
                        status=status,
                        input_tokens=100,
                        output_tokens=20,
                        cached_input_tokens=25,
                        reasoning_tokens=0,
                        usage_reported=True,
                        currency="USD",
                        is_estimated=True,
                        estimated_cost=Decimal("0.00015") if status == "completed" else None,
                        latency_ms=500,
                    )
                )

        base = "/api/v1/admin"
        period = {"date_from": "2007-04-15", "date_to": "2007-04-15"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
        ) as client:
            ordinary = {"Authorization": "Bearer " + token(target)}
            admin = {"Authorization": "Bearer " + token(actor, ["admin"])}
            for route in ("dashboard", "usage", "events", "users", f"users/{user_id}"):
                assert (
                    await client.get(f"{base}/{route}", headers=ordinary)
                ).status_code == 403
            assert (
                await client.get(
                    f"{base}/usage",
                    headers=admin,
                    params=period | {"date_to": "2006-04-17"},
                )
            ).status_code == 422
            users = (
                await client.get(
                    f"{base}/users",
                    headers=admin,
                    params=period
                    | {
                        "user_id": str(user_id),
                        "sort": "suspicion",
                        "suspicious": True,
                    },
                )
            ).json()
            assert users["total"] == 1
            assert users["items"][0]["signals"] == ["repeated_blocks"]
            assert users["items"][0]["tokens"] == 480
            assert Decimal(users["items"][0]["cost_usd"]) == Decimal("0.00015")
            report = await client.get(
                f"{base}/usage", headers=admin, params=period | {"provider": "test"}
            )
            assert report.status_code == 200, report.text
            usage = report.json()
            assert usage["totals"]["requests"] == 4
            assert usage["totals"]["cached_input_tokens"] == 100
            assert usage["totals"]["p95_latency_ms"] == 500
            assert len(usage["days"]) == 1
            assert Decimal(usage["totals"]["cost_usd"]) == Decimal("0.00015")
            assert Decimal(usage["days"][0]["cost_usd"]) == Decimal("0.00015")
            assert Decimal(usage["groups"][0]["cost_usd"]) == Decimal("0.00015")
            assert usage["costs"][0]["currency"] == "USD"
            events = (
                await client.get(
                    f"{base}/events",
                    headers=admin,
                    params=period | {"user_id": str(user_id), "limit": 2},
                )
            ).json()
            assert events["total"] == 3
            assert len(events["items"]) == 2
            assert all(event["status"] == "blocked" for event in events["items"])
            dashboard = await client.get(
                f"{base}/dashboard", headers=admin, params=period
            )
            assert dashboard.status_code == 200, dashboard.text
            assert dashboard.json()["totals"]["registrations"] == 2
            for action, status in (("ban", "banned"), ("unban", "active")):
                path = f"{base}/users/{user_id}"
                assert (
                    await client.post(
                        f"{path}/{action}", headers=admin, json={"reason": "Test"}
                    )
                ).status_code == 204
                result = await client.get(path, params=period, headers=admin)
                assert result.status_code == 200, result.text
                details = result.json()
                assert details["user"]["status"] == status
                assert details["moderation"][0]["action"] == action
                assert details["usage"]["totals"]["requests"] == 4
            assert changes == [(target, True), (target, False)]
    finally:
        async with transaction(factory) as session:
            await session.execute(
                delete(AdminAuditLog).where(
                    AdminAuditLog.admin_user_id.in_(
                        select(User.id).where(User.keycloak_sub == actor)
                    )
                )
            )
            await session.execute(
                delete(User).where(User.keycloak_sub.in_([actor, target, idle]))
            )
        await container.close()
