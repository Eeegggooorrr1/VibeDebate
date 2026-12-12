import asyncio
import json
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
from jinja2 import ChoiceLoader, DictLoader
import pytest
from tests.support.ai import BLOCKED_MARKER
from tests.support.ai import ENV
from tests.support.ai import build_intelligence
from tests.support.ai import policy_provider

from vibedebate.ai.config import AISettings
from vibedebate.ai.content_policy.exceptions import AIContentBlockedError
from vibedebate.ai.debates.dto import ChatSeed
from vibedebate.ai.debates.exceptions import SubtopicRejectedError
from vibedebate.ai.providers.deepseek.service import DeepSeekProvider
from vibedebate.ai.providers.dto import AIMessage, AIResult, AIChunk, AIUsage
from vibedebate.ai.providers.exceptions import (
    AITransientError,
    AIInvalidResponseError,
    AIRequestRejectedError,
)
from vibedebate.ai.providers.interfaces import AIProvider
from vibedebate.ai.usage.config import UsageSettings
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.ai.usage.provider import LoggedAIProvider


def settings(**kwargs):
    return AISettings(
        deepseek_base_url="https://ai.test",
        deepseek_model="fake",
        deepseek_api_key="fake",
        ai_retry_base_delay_seconds=0,
        ai_retry_max_delay_seconds=0,
        _env_file=None,
        **kwargs
    )


class Scripted(AIProvider):
    def __init__(self, values):
        self.values, self.calls, self.requests = values, 0, []

    async def complete(self, messages, *, json_output=False, options=None):
        self.requests.append(messages)
        value = self.values[min(self.calls, len(self.values) - 1)]
        self.calls += 1
        if isinstance(value, Exception):
            raise value
        return AIResult(content=value, usage=AIUsage(input_tokens=10, output_tokens=5))

    async def stream(self, messages):
        self.calls += 1
        self.requests.append(messages)
        for value in self.values:
            if isinstance(value, Exception):
                raise value
            for char in value:
                yield AIChunk(delta=char)
        yield AIChunk(finished=True, usage=AIUsage(input_tokens=7, output_tokens=3))


@pytest.fixture
def configured_policy(monkeypatch):
    original = ENV.loader
    monkeypatch.setattr(
        ENV,
        "loader",
        ChoiceLoader(
            [
                DictLoader(
                    {
                        "policy/prohibited.jinja": "Только заданный в проверке предмет запрещен."
                    }
                ),
                original,
            ]
        ),
    )
    ENV.cache.clear()
    yield
    ENV.cache.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize("retries,expected", [(0, 1), (2, 3)])
async def test_retry_count_is_extra_attempts_and_records_every_call(retries, expected):
    source = Scripted(["invalid JSON"])
    context = AIUsageContext()
    provider = LoggedAIProvider(
        source, None, context, UsageSettings(provider="fake", model="fake")
    )
    provider._record = AsyncMock()
    ai = build_intelligence(provider, settings(ai_retry_count=retries))
    with context.scope(uuid4(), "test"):
        with pytest.raises(AIInvalidResponseError):
            await ai.generate_chat_seed({"side": "attack"})
    assert source.calls == expected
    assert provider._record.await_count == expected
    if retries:
        assert "Предыдущая попытка" in source.requests[-1][0].content


@pytest.mark.asyncio
async def test_transient_then_invalid_then_valid_uses_single_budget():
    good = json.dumps(
        dict(title="Title", description="Description", seed_claim="Claim")
    )
    source = Scripted([AITransientError(), "{}", good])
    result, _ = await build_intelligence(source, settings()).generate_chat_seed({"side": "attack"})
    assert result.title == "Title"
    assert source.calls == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status,exception",
    [
        (401, AIRequestRejectedError),
        (402, AIRequestRejectedError),
        (422, AIRequestRejectedError),
        (429, AITransientError),
        (503, AITransientError),
    ],
)
async def test_adapter_classifies_retryability(status, exception):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(status))
    ) as client:
        with pytest.raises(exception):
            await DeepSeekProvider(settings(), client).complete([])


@pytest.mark.asyncio
async def test_refusal_is_terminal_and_preserves_usage(configured_policy):
    source = Scripted(['{"content_blocked":true}'])
    provider = policy_provider(source)
    with pytest.raises(AIContentBlockedError) as error:
        await build_intelligence(provider, settings()).generate_chat_seed({"side": "attack"})
    assert source.calls == 1
    assert error.value.usage.input_tokens == 10
    assert "Перечень запретов" in source.requests[0][0].content
    assert source.requests[0][-1].role == "user"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "operation,side,reason",
    [
        ("generate_chat_subtopic", "attack", "not_debatable"),
        ("generate_chat_subtopic", "defense", "unrelated"),
        ("generate_chat_seed", "defense", "position_conflict"),
        ("check_subtopic", "defense", "position_conflict"),
    ],
)
async def test_subtopic_refusal_stops_without_retry(operation, side, reason):
    refusal = (
        {
            "candidate_conclusion": "Wrong side",
            "input_refusal": None,
            "candidate_refusal": reason,
        }
        if operation == "check_subtopic"
        else {"refusal": reason}
    )
    source = Scripted([json.dumps(refusal)])
    intelligence = build_intelligence(source, settings())
    with pytest.raises(SubtopicRejectedError) as error:
        await getattr(intelligence, operation)({"side": side})
    assert error.value.status_code == 422
    assert error.value.code == f"chat_topic_{reason}"
    assert source.calls == 1


@pytest.mark.asyncio
async def test_suggestion_retries_when_generated_thesis_conflicts_with_position():
    bad = {"title": "Topic", "description": "Description", "seed_claim": "Wrong side"}
    good = {**bad, "seed_claim": "Assigned side"}
    source = Scripted(
        [
            json.dumps(bad),
            '{"candidate_conclusion":"Wrong side","input_refusal":null,"candidate_refusal":"position_conflict"}',
            json.dumps(good),
            '{"candidate_conclusion":"Assigned side","input_refusal":null,"candidate_refusal":null}',
        ]
    )
    result, _ = await build_intelligence(source, settings()).generate_chat_subtopic(
        {"side": "defense", "opponent_position": "Assigned side"}
    )
    assert result.seed_claim == "Assigned side"
    assert source.calls == 4


@pytest.mark.asyncio
async def test_stream_policy_hides_fragmented_marker_and_collects_usage(
    configured_policy,
):
    source = Scripted([BLOCKED_MARKER])
    visible = []
    with pytest.raises(AIContentBlockedError) as error:
        async for chunk in policy_provider(source).stream(
            [AIMessage(role="user", content="Question")]
        ):
            visible.append(chunk.delta)
    assert "".join(visible) == ""
    assert source.calls == 1
    assert error.value.usage.output_tokens == 3


@pytest.mark.asyncio
async def test_chat_stream_is_not_retried():
    source = Scripted(["Partial", AITransientError()])
    visible = []
    with pytest.raises(AITransientError):
        async for chunk in policy_provider(source).stream([]):
            visible.append(chunk.delta)
    assert "".join(visible) == "Partial"
    assert source.calls == 1


@pytest.mark.asyncio
async def test_cancellation_does_not_consume_retry_attempts():
    source = Scripted([asyncio.CancelledError()])

    async def cancelled(messages, *, json_output=False, options=None):
        source.calls += 1
        raise asyncio.CancelledError()

    source.complete = cancelled
    with pytest.raises(asyncio.CancelledError):
        await build_intelligence(source, settings()).generate_chat_seed({"side": "attack"})
    assert source.calls == 1


@pytest.mark.asyncio
async def test_creation_check_runs_when_policy_is_configured(configured_policy):
    source = Scripted(['{"content_blocked":true}'])
    with pytest.raises(AIContentBlockedError):
        await build_intelligence(policy_provider(source), settings()).check_content(
            {"accepted_suggestion": "Text"}
        )
    assert source.calls == 1
