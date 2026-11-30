from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from vibedebate.ai.config import AISettings
from vibedebate.ai.providers.dto import AIMessage, AIUsage
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.summary.dto import ChatSummary, SummaryPoint, SummaryState
from vibedebate.ai.summary.builder import ChatContextBuilder
from vibedebate.ai.summary.policy import ContextCompressionPolicy
from vibedebate.repositories.debates.context_summary import ChatContextSummaryRepository
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.services.debate.compression import ContextCompressionService
from tests_helpers import prompts, build_intelligence
from vibedebate.ai.summary.service import ContextSummarizer
from vibedebate.ai.summary.input import SummaryInputBuilder
from vibedebate.ai.summary.output import SummaryOutputValidator
from vibedebate.ai.summary.dto import GeneratedChatSummary, GeneratedSummaryPoint
from vibedebate.core.config import DatabaseSettings
from vibedebate.core.db import transaction
from vibedebate.models import User, Debate, DebateChat, ChatMessage
from vibedebate.repositories.debates.analysis_evidence import AnalysisEvidenceRepository
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import SeedSettings
from vibedebate.repositories.debates.repository import DebateRepository
from test_user import migrate_test_database


def summary(source):
    return ChatSummary(
        points=[
            SummaryPoint(
                kind="position",
                speaker="user",
                claim="Conditional position",
                source_message_ids=[str(source)],
            )
        ],
        current_focus="Unresolved criterion",
    )


@pytest.mark.asyncio
async def test_compression_preserves_tail_and_uses_previous_summary():
    settings = AISettings(
        deepseek_base_url="https://test",
        deepseek_model="fake",
        compression_trigger_tokens=1000,
        compression_bytes_per_token=3,
        compression_min_batch_chars=1000,
        compression_keep_messages=2,
        compression_min_messages=2,
        compression_batch_chars=5000,
        _env_file=None,
    )
    history = [
        SimpleNamespace(
            id=uuid4(),
            sequence_no=i + 1,
            role="user" if i % 2 == 0 else "assistant",
            content="argument " * 100,
        )
        for i in range(12)
    ]
    repository = SimpleNamespace(
        get=AsyncMock(return_value=None), save=AsyncMock(return_value=True)
    )
    summarizer = SimpleNamespace(
        summarize=AsyncMock(return_value=(summary(history[0].id), AIUsage()))
    )
    service = ContextCompressionService(
        repository,
        summarizer,
        ContextCompressionPolicy(settings),
        ChatContextBuilder(prompts),
        AIUsageContext(),
    )
    result = await service.prepare_compressed_context(uuid4(), uuid4(), uuid4(), history, [], {})
    assert result.messages[-2:] == [
        AIMessage(role=m.role, content=m.content) for m in history[-2:]
    ]
    assert (
        result.messages[0].role == "system"
        and "conversation_summary" in result.messages[0].content
    )
    assert summarizer.summarize.await_count >= 2
    assert summarizer.summarize.call_args.args[2] is not None
    assert repository.save.call_args.args[2] <= history[-3].sequence_no


@pytest.mark.asyncio
async def test_failed_compression_keeps_available_history_and_future_summary_is_ignored():
    settings = AISettings(
        deepseek_base_url="https://test",
        deepseek_model="fake",
        compression_trigger_tokens=1000,
        compression_bytes_per_token=3,
        compression_min_batch_chars=1000,
        compression_keep_messages=2,
        compression_min_messages=2,
        _env_file=None,
    )
    history = [
        SimpleNamespace(
            id=uuid4(), sequence_no=i + 1, role="user", content="text " * 200
        )
        for i in range(6)
    ]
    repository = SimpleNamespace(get=AsyncMock(return_value=None), save=AsyncMock())
    service = ContextCompressionService(
        repository,
        SimpleNamespace(summarize=AsyncMock(side_effect=AIInvalidResponseError())),
        ContextCompressionPolicy(settings),
        ChatContextBuilder(prompts),
        AIUsageContext(),
    )
    expected = [AIMessage(role=m.role, content=m.content) for m in history]
    assert (
        await service.prepare_compressed_context(uuid4(), uuid4(), uuid4(), history, [], {})
    ).messages == expected
    repository.save.assert_not_awaited()
    assert (
        service.builder.build_prompt_history(
            history,
            SummaryState(
                summary=summary(history[0].id),
                covered_through_sequence_no=99,
                version=1,
            ),
        )
        == expected
    )


@pytest.mark.asyncio
async def test_summary_rejects_fabricated_sources():
    settings = AISettings(
        deepseek_base_url="https://test",
        deepseek_model="fake",
        ai_retry_count=0,
        _env_file=None,
    )
    ai = build_intelligence(object(), settings)
    ai.generation.generate = AsyncMock(
        return_value=(
            GeneratedChatSummary(
                points=[
                    GeneratedSummaryPoint(
                        kind="position", speaker="user", claim="Claim", sources=[99]
                    )
                ],
                current_focus="Focus",
            ),
            AIUsage(),
        )
    )
    summarizer = ContextSummarizer(
        ai.generation,
        prompts,
        ai.retry,
        settings,
        SummaryInputBuilder(),
        SummaryOutputValidator(settings),
    )
    with pytest.raises(AIInvalidResponseError):
        await summarizer.summarize(
            {}, [dict(id=str(uuid4()), role="user", content="argument")]
        )


@pytest.mark.asyncio
async def test_summary_repository_compare_and_swap(migrate_test_database):
    engine = create_async_engine(DatabaseSettings(postgres_db="vibedebate_test").url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with transaction(factory) as session:
            await SeedService(session, SeedSettings()).load_data()
            owner = User(keycloak_sub=str(uuid4()))
            session.add(owner)
            await session.flush()
            debate = Debate(
                user_id=owner.id,
                mode="advanced",
                custom_topic="Test",
                topic_title="Test",
                user_position="Position",
                opponent_position="Other",
            )
            session.add(debate)
            await session.flush()
            persona = await DebateRepository(session).get_available_opponent(None, 1)
            chat = DebateChat(
                debate_id=debate.id,
                user_id=owner.id,
                side="attack",
                title="Test",
                description="Description",
                seed_claim="Claim",
                user_role="defender",
                opponent_persona_id=persona.id,
                difficulty=1,
            )
            session.add(chat)
            await session.flush()
        async with transaction(factory) as session:
            other = DebateChat(
                debate_id=debate.id,
                user_id=owner.id,
                side="attack",
                title="Other",
                description="Other",
                seed_claim="Other",
                user_role="defender",
                opponent_persona_id=persona.id,
                difficulty=1,
            )
            session.add(other)
            await session.flush()
            messages = [
                ChatMessage(
                    chat_id=chat.id,
                    sequence_no=sequence,
                    role="user",
                    content=f"Original {sequence}",
                    generation_status="failed" if sequence == 2 else "completed",
                )
                for sequence in range(1, 5)
            ]
            foreign = ChatMessage(
                chat_id=other.id,
                sequence_no=1,
                role="user",
                content="Other chat private text",
                generation_status="completed",
            )
            session.add_all(messages + [foreign])
            await session.flush()
        evidence = await AnalysisEvidenceRepository(factory).candidates(
            chat.id, 3, [foreign.id, messages[3].id, messages[1].id, messages[2].id], 2
        )
        assert [message.id for message in evidence] == [messages[0].id, messages[2].id]
        assert [message.content for message in evidence] == ["Original 1", "Original 3"]
        repository = ChatContextSummaryRepository(factory)
        value = summary(uuid4())
        assert await repository.save(chat.id, value, 10, 0)
        assert not await repository.save(chat.id, value, 20, 0)
        assert await repository.save(chat.id, value, 20, 1)
        assert not await repository.save(chat.id, value, 30, 1)
        assert not await repository.save(chat.id, value, 10, 2)
        assert (await repository.get(chat.id)).covered_through_sequence_no == 20
        async with transaction(factory) as session:
            await session.delete(await session.get(User, owner.id))
        assert await repository.get(chat.id) is None
    finally:
        await engine.dispose()


def test_summary_input_is_normalized_and_output_sources_are_restored():
    source = str(uuid4())
    previous = summary(source)
    inputs = SummaryInputBuilder().build(
        dict(topic="Topic", persona="secret-role", victory_marker="token"),
        [
            dict(
                id=source,
                role="user",
                content="Exact original text",
                ignored="metadata",
            )
        ],
        previous,
    )
    assert inputs.context == {"topic": "Topic"}
    assert inputs.messages == [
        dict(source=0, role="user", content="Exact original text")
    ]
    assert inputs.previous_summary["points"][0]["sources"] == [0]
    generated = GeneratedChatSummary(
        points=[
            GeneratedSummaryPoint(
                kind="position", speaker="user", claim="Claim", sources=[0, 0]
            )
        ],
        current_focus="Focus",
    )
    restored = SummaryOutputValidator(
        AISettings(
            deepseek_base_url="https://test", deepseek_model="fake", _env_file=None
        )
    ).restore(generated, inputs)
    assert restored.points[0].source_message_ids == [source]


@pytest.mark.asyncio
async def test_loaded_summary_and_tail_stay_consistent_if_another_request_advances_state():
    settings = AISettings(
        deepseek_base_url="https://test", deepseek_model="fake", _env_file=None
    )
    old = SummaryState(
        summary=summary(uuid4()), covered_through_sequence_no=4, version=1
    )
    newer = SummaryState(
        summary=summary(uuid4()), covered_through_sequence_no=20, version=2
    )
    repository = SimpleNamespace(get=AsyncMock(return_value=newer))
    service = ContextCompressionService(
        repository,
        object(),
        ContextCompressionPolicy(settings),
        ChatContextBuilder(prompts),
        AIUsageContext(),
    )
    history = [SimpleNamespace(sequence_no=5, role="user", content="Current message")]
    result = await service.prepare_compressed_context(
        uuid4(), uuid4(), uuid4(), history, [], {}, state=old
    )
    assert result.messages == service.builder.build_prompt_history(history, old)
    repository.get.assert_not_awaited()
