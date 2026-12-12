from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container, setup_chat
from tests.support.identity import token
from vibedebate.core.db import transaction
from vibedebate.main import create_app
from vibedebate.models.analysis import LLMUsageEvent
from vibedebate.models.usage import SubscriptionPlan, UserSubscription
from vibedebate.models.user import User


@pytest.mark.asyncio
async def test_weekly_quota_history_pro_and_expiry(migrate_test_database):
    container, provider = build_debate_test_container()
    subject = str(uuid4())
    factory = await container.get(async_sessionmaker[AsyncSession])
    user, chat = await setup_chat(factory, subject)
    headers = {"Authorization": f"Bearer {token(subject)}"}
    now = datetime.now(timezone.utc)
    try:
        async with transaction(factory) as session:
            free = await session.get_one(SubscriptionPlan, "free")
            for when, spend in (
                (now, free.weekly_budget_usd_nanos // 2),
                (now, free.weekly_budget_usd_nanos // 2),
                (now - timedelta(days=7), 2_000_000),
            ):
                session.add(
                    LLMUsageEvent(
                        user_id=user,
                        created_at=when,
                        provider="test",
                        model="test",
                        operation_type="opponent_reply",
                        input_tokens=40,
                        output_tokens=0,
                        cached_input_tokens=0,
                        reasoning_tokens=0,
                        latency_ms=12,
                        currency="USD",
                        estimated_cost=Decimal(spend).scaleb(-9),
                        usage_reported=True,
                        is_estimated=False,
                        status="completed",
                    )
                )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
            headers=headers,
        ) as client:
            week = (await client.get("/api/v1/me/usage")).json()
            assert week["plan"] == "free" and week["limit_reached"]
            assert week["pro_weekly_budget_multiplier"] == 10
            assert week["weekly_percent"] == 100 and len(week["days"]) == 7
            assert "token" not in str(week)
            assert "cost" not in str(week) and "USD" not in str(week)
            month = (await client.get("/api/v1/me/usage?period=month")).json()
            assert (
                len(month["days"]) == 30
                and sum(day["percent"] > 0 for day in month["days"]) == 2
            )
            refused = await client.post(
                f"/api/v1/chats/{chat}/messages",
                json={"content": "Argument"},
                headers={"Idempotency-Key": "limit"},
            )
            assert refused.status_code == 429, refused.text
            assert refused.json()["error"]["code"] == "usage_limit_reached"
            assert (await client.get(f"/api/v1/chats/{chat}/messages")).json() == []
            assert (
                await client.post("/api/v1/me/subscription/demo")
            ).status_code == 404
            async with transaction(factory) as session:
                session.add(UserSubscription(
                    user_id=user, plan_key="pro", started_at=now,
                    expires_at=now + timedelta(days=30),
                ))
            pro = (await client.get("/api/v1/me/usage")).json()
            assert pro["plan"] == "pro" and 0 < pro["weekly_percent"] < 100
            assert 27 <= (datetime.fromisoformat(pro["expires_at"]) - now).days <= 31
            async with transaction(factory) as session:
                subscription = await session.get_one(UserSubscription, user)
                subscription.expires_at = now - timedelta(seconds=1)
            assert (await client.get("/api/v1/me/usage")).json()["limit_reached"]
            async with transaction(factory) as session:
                subscription = await session.get_one(UserSubscription, user)
                subscription.expires_at = now + timedelta(days=30)
            assert (await client.delete("/api/v1/me/subscription")).status_code == 204
            assert (await client.get("/api/v1/me/usage")).json()["plan"] == "free"
        provider.complete.assert_not_called()
        provider.stream.assert_not_called()
    finally:
        async with transaction(factory) as session:
            await session.execute(delete(User).where(User.id == user))
        await container.close()
