from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container, setup_chat
from tests.support.identity import token
from vibedebate.ai.analysis.dto import AnalysisResult
from vibedebate.ai.providers.dto import AIChunk, AIResult, AISource
from vibedebate.core.db import transaction
from vibedebate.main import create_app
from vibedebate.models.debate import DebateChat
from vibedebate.models.user import User


@pytest.mark.parametrize("mode", ["advanced", "basic"])
async def test_chat_model_selection_and_sources_survive_replay(migrate_test_database, mode):
    model = "deepseek-v4-pro" if mode == "advanced" else "deepseek-flash"
    source = AISource(url="https://example.com/report", title="Отчёт", start_index=0, end_index=17)

    async def stream(messages, *, options):
        instruction = messages[0].content
        if "Найди в интернете подтверждение" in instruction:
            assert model == "deepseek-v4-pro"
            assert options.model == "deepseek-flash" and options.web_search
            yield AIChunk(delta="В отчёте указана дата публикации.")
            yield AIChunk(finished=True, sources=[source])
        elif model == "deepseek-v4-pro":
            assert options.model == model and not options.web_search
            assert "web_evidence" in instruction and "В отчёте указана дата публикации." in instruction
            yield AIChunk(delta="Официальный отчёт подтверждает дату.")
            yield AIChunk(finished=True)
        else:
            assert options.model == model and options.web_search
            assert "Проверка фактов в интернете" in instruction
            yield AIChunk(searching=True)
            yield AIChunk(delta="Официальный отчёт подтверждает дату.")
            yield AIChunk(finished=True, sources=[source])

    def analyze(messages):
        assert "Проверка фактов в интернете" not in messages[0].content
        return AnalysisResult(
            is_substantive=False, overall_score=None, confidence=1, dimensions=[], strengths=[],
            conduct_flags=[], issues=[], next_step="",
        )

    container, provider = build_debate_test_container(analyze)
    provider.stream.side_effect = stream
    provider.complete.return_value = AIResult(content='{"search": true}')
    subject = str(uuid4())
    factory = await container.get(async_sessionmaker[AsyncSession])
    user, chat = await setup_chat(factory, subject, mode=mode)
    async with transaction(factory) as session:
        (await session.get_one(DebateChat, chat)).attack_hint = "Практический пример"
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
            headers={"Authorization": f"Bearer {token(subject)}"},
        ) as client:
            path = f"/api/v1/chats/{chat}/messages"
            body = {"content": "Когда опубликованы результаты?", "model": model, "web_search": True}
            headers = {"Idempotency-Key": "model-choice"}
            invalid = await client.post(path, json=body | {"model": "unknown"}, headers=headers)
            assert invalid.status_code == 422
            response = await client.post(path, json=body, headers=headers)
            assert response.status_code == 200 and "event: web_search_started" in response.text
            assert "event: message_completed" in response.text, response.text
            rows = (await client.get(path)).json()
            assert rows[-1]["sources"][0]["url"] == "https://example.com/report"
            assert rows[-1]["sources"][0]["start_index"] == (None if model == "deepseek-v4-pro" else 0)
            replay = await client.post(path, json=body, headers=headers)
            assert "event: message_status" in replay.text
            assert "https://example.com/report" in replay.text
            assert provider.stream.call_count == (2 if model == "deepseek-v4-pro" else 1)
            provider.complete.assert_awaited_once()
    finally:
        async with transaction(factory) as session:
            await session.execute(delete(User).where(User.id == user))
        await container.close()
