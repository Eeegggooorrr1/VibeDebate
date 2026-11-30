import asyncio
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from dishka import Provider, Scope, make_async_container, provide
from dishka.integrations.fastapi import FastapiProvider
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from test_user import PUBLIC, SETTINGS, migrate_test_database, token
from vibedebate.ai.analysis.dto import AnalysisResult
from vibedebate.ai.analysis.interfaces import MessageAnalyzer
from vibedebate.ai.providers.interfaces import AIProvider
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import SeedSettings, UserSettings
from vibedebate.core.config.analysis_worker import AnalysisWorkerSettings
from vibedebate.core.db import transaction
from vibedebate.core.di.config import ConfigProvider
from vibedebate.core.di.container import (
    ApplicationProvider,
    AuthenticationProvider,
    DebateProvider,
    InfrastructureProvider,
)
from vibedebate.main import create_app
from vibedebate.models.analysis import LLMUsageEvent, MessageAnalysis
from vibedebate.models.debate import ChatMessage, Debate, DebateChat
from vibedebate.models.usage import SubscriptionPlan, UserSubscription
from vibedebate.models.user import User
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.services.debate.analysis_events import AnalysisEvents
from vibedebate.services.user.tokens import TokenVerifier


def setup(analyze=None, *, extra_providers=()):
    provider = AsyncMock(spec=AIProvider)
    analyzer = AsyncMock(spec=MessageAnalyzer)
    analyzer.evaluate_message.side_effect = analyze

    class Override(Provider):
        @provide(scope=Scope.APP, override=True)
        def identity_settings(self) -> UserSettings:
            return SETTINGS

        @provide(scope=Scope.APP, override=True)
        def verifier(self, client: httpx.AsyncClient) -> TokenVerifier:
            verifier = TokenVerifier(SETTINGS, client)
            verifier.keys, verifier.expires_at = [PUBLIC], time.monotonic() + 300
            return verifier

        @provide(scope=Scope.APP, override=True)
        def provider(self) -> AIProvider:
            return provider

        @provide(scope=Scope.APP, override=True)
        def analyzer(self) -> MessageAnalyzer:
            return analyzer

        @provide(scope=Scope.APP, override=True)
        def worker_settings(self) -> AnalysisWorkerSettings:
            return AnalysisWorkerSettings(
                scan_seconds=0.02,
                lease_seconds=0.5,
                renew_seconds=0.1,
                pending_grace_seconds=0,
                stream_duration_seconds=1,
            )

    return (
        make_async_container(
            ConfigProvider(),
            InfrastructureProvider(),
            ApplicationProvider(),
            DebateProvider(),
            *extra_providers,
            AuthenticationProvider(),
            FastapiProvider(),
            Override(),
        ),
        provider,
    )


async def setup_chat(factory, subject):
    async with transaction(factory) as session:
        await SeedService(session, SeedSettings()).load_data()
        user = User(keycloak_sub=subject)
        session.add(user)
        await session.flush()
        repo = DebateRepository(session)
        persona = await repo.get_available_opponent(None, 1)
        debate = await repo.insert_entity(
            Debate(
                user_id=user.id,
                mode="advanced",
                custom_topic="Topic",
                topic_title="Topic",
                user_position="Yes",
                opponent_position="No",
            )
        )
        chat = await repo.insert_entity(
            DebateChat(
                debate_id=debate.id,
                user_id=user.id,
                side="attack",
                title="Argument",
                description="",
                seed_claim="Claim",
                user_role="attacker",
                opponent_persona_id=persona.id,
                difficulty=1,
            )
        )
        return user.id, chat.id


@pytest.mark.asyncio
async def test_weekly_quota_history_pro_and_expiry(migrate_test_database):
    container, provider = setup()
    subject = str(uuid4())
    factory = await container.get(async_sessionmaker[AsyncSession])
    user, chat = await setup_chat(factory, subject)
    headers = {"Authorization": f"Bearer {token(subject)}"}
    now = datetime.now(timezone.utc)
    try:
        async with transaction(factory) as session:
            free = await session.get_one(SubscriptionPlan, "free")
            for when, spend in (
                (now, free.weekly_tokens // 2),
                (now, free.weekly_tokens // 2),
                (now - timedelta(days=7), 2_000),
            ):
                session.add(
                    LLMUsageEvent(
                        user_id=user,
                        created_at=when,
                        provider="test",
                        model="test",
                        operation_type="opponent_reply",
                        input_tokens=spend,
                        output_tokens=0,
                        cached_input_tokens=0,
                        reasoning_tokens=0,
                        latency_ms=12,
                        currency="USD",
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
            assert week["weekly_percent"] == 100 and len(week["days"]) == 7
            assert "token" not in str(week)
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
            ).status_code == 204
            pro = (await client.get("/api/v1/me/usage")).json()
            assert pro["plan"] == "pro" and 0 < pro["weekly_percent"] < 100
            assert 27 <= (datetime.fromisoformat(pro["expires_at"]) - now).days <= 31
            assert (
                await client.post("/api/v1/me/subscription/demo")
            ).status_code == 204
            assert (await client.get("/api/v1/me/usage")).json()["expires_at"] == pro[
                "expires_at"
            ]
            async with transaction(factory) as session:
                subscription = await session.get_one(UserSubscription, user)
                subscription.expires_at = now - timedelta(seconds=1)
            assert (await client.get("/api/v1/me/usage")).json()["limit_reached"]
            assert (
                await client.post("/api/v1/me/subscription/demo")
            ).status_code == 204
            assert (await client.delete("/api/v1/me/subscription")).status_code == 204
            assert (await client.get("/api/v1/me/usage")).json()["plan"] == "free"
        provider.complete.assert_not_called()
        provider.stream.assert_not_called()
    finally:
        async with transaction(factory) as session:
            await session.execute(delete(User).where(User.id == user))
        await container.close()


@pytest.mark.asyncio
async def test_expired_analysis_recovers_and_notifies_chat_subscriber(
    migrate_test_database,
):
    proceed = asyncio.Event()
    calls = []

    async def analyze(messages):
        calls.append(messages[-1].content)
        await proceed.wait()
        return AnalysisResult(
            is_substantive=True,
            overall_score=75,
            confidence=1,
            dimensions=[],
            strengths=[],
            conduct_flags=[],
            issues=[],
            next_step="",
        )

    container, provider = setup(analyze)
    subject = str(uuid4())
    stranger = str(uuid4())
    engine = await container.get(AsyncEngine)
    factory = await container.get(async_sessionmaker[AsyncSession])
    user, chat = await setup_chat(factory, subject)
    expected = []
    async with transaction(factory) as session:
        for sequence, state in enumerate(("running", "pending"), start=1):
            message = await DebateRepository(session).insert_entity(
                ChatMessage(
                    chat_id=chat,
                    sequence_no=sequence,
                    role="user",
                    content=f"Argument {sequence}",
                    generation_status="completed",
                )
            )
            expected.append(message.id)
            session.add(
                MessageAnalysis(
                    message_id=message.id,
                    analysis_status=state,
                    claim_token=uuid4() if state == "running" else None,
                    lease_until=(
                        (datetime.now(timezone.utc) - timedelta(seconds=1))
                        if state == "running"
                        else None
                    ),
                )
            )

    app = create_app(container)
    try:
        async with app.router.lifespan_context(app):
            events = await container.get(AnalysisEvents)
            assert events.settings.stream_duration_seconds == 1
            async with asyncio.timeout(12), httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                while not events.connected:
                    await asyncio.sleep(0.01)
                denied = await client.get(
                    f"/api/v1/chats/{chat}/analysis-events",
                    headers={"Authorization": f"Bearer {token(stranger)}"},
                )
                assert denied.status_code == 404
                stream = asyncio.create_task(
                    client.get(
                        f"/api/v1/chats/{chat}/analysis-events",
                        headers={"Authorization": f"Bearer {token(subject)}"},
                    )
                )
                while not events.subscribers.get(chat) or len(calls) < 2:
                    await asyncio.sleep(0.01)
                proceed.set()
                result = await stream
                assert result.headers["content-type"].startswith("text/event-stream")
                assert result.text.count("event: analysis_ready") == 2
                assert all(str(message) in result.text for message in expected)
                async with factory() as session:
                    assert (
                        await session.scalar(
                            select(func.count())
                            .select_from(MessageAnalysis)
                            .where(
                                MessageAnalysis.message_id.in_(expected),
                                MessageAnalysis.analysis_status == "completed",
                                MessageAnalysis.lease_until.is_(None),
                            )
                        )
                        == 2
                    )
        assert sorted(calls) == ["Argument 1", "Argument 2"]
        provider.complete.assert_not_called()
    finally:
        async with transaction(factory) as session:
            await session.execute(
                delete(User).where(User.keycloak_sub.in_([subject, stranger]))
            )
        await engine.dispose()
