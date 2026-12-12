import json

import httpx
import pytest
from tests.support.ai import build_intelligence

from vibedebate.ai.config import AISettings
from vibedebate.ai.providers.deepseek.service import DeepSeekProvider
from vibedebate.ai.providers.dto import AIMessage, AIStreamOptions
from vibedebate.ai.providers.exceptions import AIError

MESSAGES = [AIMessage(role="user", content="test")]


@pytest.mark.parametrize(
    "model,tool",
    [("deepseek-flash", "deepseek_web_search"), ("deepseek-v4-pro", "web_search")],
)
async def test_native_search_streaming_and_safe_citations(model, tool):
    events = [
        {"type": "response.web_search_call.searching"},
        {"type": "response.output_text.delta", "delta": "Источник"},
        {"type": "response.output_text.annotation.added", "annotation": {
            "type": "url_citation", "title": "Official report", "url": "https://example.com/report",
            "start_index": 0, "end_index": 8,
        }},
        {"type": "response.output_text.annotation.added", "annotation": {
            "type": "url_citation", "url": "javascript:alert(1)",
        }},
        {"type": "response.completed", "response": {"usage": {
            "input_tokens": 40, "output_tokens": 12, "input_tokens_details": {"cached_tokens": 10},
        }}},
    ]

    def handle(request):
        assert request.url.path == "/responses"
        body = json.loads(request.content)
        assert body["model"] == model
        assert body["tools"] == [{"type": tool}]
        assert body["tool_choice"] == "auto"
        return httpx.Response(200, text="".join(f"data: {json.dumps(event)}\n\n" for event in events))

    settings = AISettings(
        deepseek_base_url="https://deepseek.test",
        deepseek_model="deepseek-flash",
        deepseek_api_key="test-key",
        _env_file=None,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        chunks = [chunk async for chunk in DeepSeekProvider(settings, client).stream(
            MESSAGES, options=AIStreamOptions(model=model, web_search=True)
        )]
    assert chunks[0].searching
    assert chunks[1].delta == "Источник"
    assert chunks[-1].finished and chunks[-1].usage.cached_input_tokens == 10
    assert len(chunks[-1].sources) == 1
    assert chunks[-1].sources[0].end_index == 8

@pytest.mark.asyncio
async def test_deepseek_completion_and_stream_protocol():
    def handle(request):
        body = json.loads(request.content)
        assert request.headers["authorization"] == "Bearer test-key"
        assert request.url.path == "/chat/completions"
        if body["stream"]:
            return httpx.Response(
                200,
                text=': heartbeat\n\ndata: {"choices":[{"delta":{"content":"hello"},"finish_reason":null}]}\n\ndata: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":4,"completion_tokens":2}}\n\ndata: [DONE]\n\n',
            )
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"ok":true}'}, "finish_reason": "stop"}
                ],
                "usage": {"prompt_tokens": 4, "completion_tokens": 2},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        provider = DeepSeekProvider(
            AISettings(
                deepseek_base_url="https://deepseek.test",
                deepseek_model="test-model",
                deepseek_api_key="test-key",
                _env_file=None,
            ),
            client,
        )
        result = await provider.complete(MESSAGES, json_output=True)
        assert result.usage.input_tokens == 4
        chunks = [c async for c in provider.stream(MESSAGES)]
        assert "".join(c.delta for c in chunks) == "hello"
        assert chunks[-1].finished
        assert chunks[-2].usage.output_tokens == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        "data: [DONE]\n\n",
        'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\n',
        'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n',
        "data: invalid\n\n",
    ],
)
async def test_deepseek_rejects_incomplete_streams(payload):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, text=payload))
    ) as client:
        provider = DeepSeekProvider(
            AISettings(
                deepseek_base_url="https://deepseek.test",
                deepseek_model="test-model",
                deepseek_api_key="test",
                _env_file=None,
            ),
            client,
        )
        with pytest.raises(AIError):
            [c async for c in provider.stream(MESSAGES)]


@pytest.mark.asyncio
async def test_deepseek_outage_and_invalid_structured_result():
    for status, data in [
        (503, {}),
        (200, {"choices": []}),
        (200, {"choices": [{"finish_reason": "stop", "message": {"content": None}}]}),
    ]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(status, json=data))
        ) as client:
            provider = DeepSeekProvider(
                AISettings(
                    deepseek_base_url="https://deepseek.test",
                    deepseek_model="test-model",
                    deepseek_api_key="test",
                    _env_file=None,
                ),
                client,
            )
            with pytest.raises(AIError):
                await provider.complete(MESSAGES)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]
                },
            )
        )
    ) as client:
        settings = AISettings(
            deepseek_base_url="https://deepseek.test",
            deepseek_model="test-model",
            deepseek_api_key="test",
            _env_file=None,
        )
        with pytest.raises(AIError, match="structured"):
            await build_intelligence(DeepSeekProvider(settings, client), settings).generate_debate_plan(
                {}
            )
