import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from tests.support.ai import prompts, policy

from vibedebate.ai.analysis.config import AnalysisSettings
from vibedebate.ai.analysis.evidence import (
    AnalysisEvidencePolicy,
    AnalysisEvidenceRenderer,
)
from vibedebate.ai.config import AISettings
from vibedebate.ai.content_policy.provider import ContentPolicyAIProvider
from vibedebate.ai.generation.budget import ContextBudgetPolicy
from vibedebate.ai.providers.deepseek.service import DeepSeekProvider
from vibedebate.ai.providers.dto import AIMessage, AIGenerationOptions
from vibedebate.ai.usage.config import UsageSettings
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.ai.usage.provider import LoggedAIProvider
from vibedebate.core.config.analysis_worker import AnalysisWorkerSettings
from vibedebate.services.usage import UsageQuota


def test_original_numeric_conditions_are_preserved_without_rewriting_or_losing_latest_answer():
    cases = json.loads(
        (Path(__file__).parents[1] / "fixtures/context_fidelity.json").read_text(
            encoding="utf-8"
        )
    )
    case = next(case for case in cases if case["key"] == "old_cost_calculation")
    messages = (
        [AIMessage(role="system", content="Summary omits original numbers")]
        + [AIMessage(role=role, content=text) for role, text in case["history"][-7:]]
        + [AIMessage(role="user", content=case["answer"])]
    )
    candidate = SimpleNamespace(
        id=UUID(int=1), role="user", sequence_no=1, content=case["history"][0][1]
    )
    settings = AISettings(
        deepseek_base_url="https://test", deepseek_model="fake", _env_file=None
    )
    renderer = AnalysisEvidenceRenderer(
        AnalysisSettings(), prompts, ContextBudgetPolicy(settings)
    )
    result = renderer.attach(messages, [candidate])
    assert result[-1] == messages[-1]
    assert result[-2] == messages[-2]
    block = next(
        message.content
        for message in result
        if "<original_context_sources>" in message.content
    )
    sources = json.loads(
        block.split("<original_context_sources>")[1].split(
            "</original_context_sources>"
        )[0]
    )
    assert sources[0]["content"] == candidate.content
    assert sources[0]["message_id"] == str(candidate.id)
    assert len(messages) == 9


def test_evidence_is_bounded_by_actual_generation_budget_and_never_truncated():
    settings = AISettings(
        deepseek_base_url="https://test",
        deepseek_model="fake",
        ai_max_context_chars=1000,
        _env_file=None,
    )
    messages = [AIMessage(role="user", content="Argument")]
    candidate = SimpleNamespace(
        id=uuid4(), role="user", sequence_no=1, content="x" * 2000
    )
    renderer = AnalysisEvidenceRenderer(
        AnalysisSettings(), prompts, ContextBudgetPolicy(settings)
    )
    assert renderer.attach(messages, [candidate]) == messages
    settings.ai_max_context_chars = 60000
    renderer.settings = replace(AnalysisSettings(), evidence_max_chars=1000)
    assert renderer.attach(messages, [candidate]) == messages


@pytest.mark.asyncio
async def test_generation_options_pass_through_logging_and_content_policy_to_http():
    bodies = []

    def respond(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            },
        )

    settings = AISettings(
        deepseek_base_url="https://test",
        deepseek_model="fake",
        deepseek_api_key="fake",
        _env_file=None,
    )
    repository = SimpleNamespace(record=AsyncMock())
    usage = AIUsageContext()
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        provider = LoggedAIProvider(
            ContentPolicyAIProvider(DeepSeekProvider(settings, client), policy),
            repository,
            usage,
            UsageSettings(provider="fake", model="fake"),
        )
        with usage.scope(uuid4(), "analysis"):
            await provider.complete(
                [], json_output=True, options=AIGenerationOptions(temperature=0)
            )
        with usage.scope(uuid4(), "suggestion"):
            await provider.complete([], json_output=True)
        assert bodies[0]["temperature"] == 0
        assert "temperature" not in bodies[1]
        assert repository.record.await_count == 2


@pytest.mark.asyncio
async def test_analyzer_uses_summary_only_for_retrieval_not_as_evaluated_evidence(
    monkeypatch,
):
    from contextlib import asynccontextmanager
    from vibedebate.services.debate import analysis as module
    from vibedebate.ai.summary.builder import ChatContextBuilder
    from vibedebate.ai.summary.dto import (
        SummaryState,
        ChatSummary,
        SummaryPoint,
        ContextWindow,
    )
    from vibedebate.ai.prompts.references import ReplyReferenceRenderer
    from vibedebate.services.debate.analysis import AnalysisService

    marker = "LOSSY_SUMMARY_MUST_NOT_REACH_ANALYZER"
    state = SummaryState(
        summary=ChatSummary(
            points=[
                SummaryPoint(
                    kind="position",
                    speaker="user",
                    claim=marker,
                    source_message_ids=[str(uuid4())],
                )
            ],
            current_focus=marker,
        ),
        covered_through_sequence_no=4,
        version=1,
    )
    message = SimpleNamespace(
        id=uuid4(),
        sequence_no=6,
        role="user",
        content="Actual argument",
        reply_to_message_id=None,
        reply_to_content=None,
    )
    history = [
        SimpleNamespace(sequence_no=5, role="assistant", content="Actual objection"),
        message,
    ]
    chat = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
        debate_id=uuid4(),
        side="attack",
        seed_claim="Claim",
    )
    debate = SimpleNamespace(topic_title="Topic", user_position="Position")
    repository = SimpleNamespace(
        message_context=AsyncMock(return_value=(message, chat, debate)),
        completed_history=AsyncMock(return_value=history),
    )
    monkeypatch.setattr(module, "DebateRepository", lambda session: repository)

    @asynccontextmanager
    async def factory():
        yield object()

    compression = SimpleNamespace(
        repository=SimpleNamespace(load=AsyncMock(return_value=state)),
        builder=ChatContextBuilder(prompts),
        prepare_compressed_context=AsyncMock(
            return_value=ContextWindow(
                [AIMessage(role="system", content=marker)]
                + [AIMessage(role=m.role, content=m.content) for m in history],
                state,
            )
        ),
    )
    grounding = SimpleNamespace(
        attach_analysis_evidence=AsyncMock(side_effect=lambda messages, *args: messages)
    )
    service = AnalysisService(
        factory,
        None,
        None,
        None,
        AIUsageContext(),
        ReplyReferenceRenderer(prompts.settings, prompts),
        compression,
        grounding,
        AnalysisWorkerSettings(),
        UsageQuota(),
    )
    context = await service._load_analysis_context(message.id)
    assert context.messages[-1].content == "Actual argument"
    assert context.messages[-2].content == "Actual objection"
    assert all(marker not in item.content for item in context.messages)
    assert grounding.attach_analysis_evidence.call_args.args[2] == state
