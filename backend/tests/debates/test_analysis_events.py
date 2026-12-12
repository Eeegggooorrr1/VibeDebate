import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container, setup_chat
from tests.support.identity import token
from vibedebate.ai.analysis.dto import AnalysisResult
from vibedebate.core.db import transaction
from vibedebate.main import create_app
from vibedebate.models.analysis import MessageAnalysis
from vibedebate.models.debate import ChatMessage
from vibedebate.models.user import User
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.services.debate.analysis_events import AnalysisEvents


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

    container, provider = build_debate_test_container(analyze)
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
