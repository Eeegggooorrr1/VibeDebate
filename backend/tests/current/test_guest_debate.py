from asyncio import gather
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4
from unittest.mock import AsyncMock

from altcha import Payload, solve_challenge
import httpx
import pytest
from limits.aio.storage import RedisStorage
from limits.aio.strategies import MovingWindowRateLimiter
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from vibedebate.ai.guest.service import GuestDebateAI
from vibedebate.ai.providers.dto import AIResult, AIUsage
from vibedebate.ai.providers.exceptions import AITransientError
from vibedebate.core.config import CacheSettings, DatabaseSettings
from vibedebate.core.db import create_engine
from vibedebate.core.di.container import build_container
from vibedebate.main import create_app
from vibedebate.models.guest import GuestDailySpend
from vibedebate.repositories.guest.budget import PostgresGuestBudgetRepository
from vibedebate.repositories.guest.challenges import RedisGuestChallengeRepository
from vibedebate.repositories.guest.rate_limits import RedisGuestRateLimits
from vibedebate.services.guest.challenge import GuestChallengeService
from vibedebate.services.guest.config import GuestProtectionSettings
from vibedebate.services.guest.exceptions import GuestChallengeInvalidError, GuestRateLimitedError
from vibedebate.services.guest.service import GuestDebateService


@pytest.fixture
async def guest_transport(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-flash")
    original = GuestDebateService.reply
    issue = GuestDebateService.issue_challenge
    fake_budget = AsyncMock(spec=PostgresGuestBudgetRepository)
    fake_budget.reserve.return_value = datetime.now(UTC).date()
    fake_budget.is_exhausted.return_value = False
    rates = AsyncMock()
    rates.needs_challenge.return_value = False
    challenges = AsyncMock()

    def with_test_adapters(service):
        return replace(service, rates=rates, budget=fake_budget, challenges=challenges)

    async def reply_with_test_adapters(service, *args):
        return await original(with_test_adapters(service), *args)

    async def issue_with_test_adapters(service, *args):
        return await issue(with_test_adapters(service), *args)

    monkeypatch.setattr(GuestDebateService, "reply", reply_with_test_adapters)
    monkeypatch.setattr(GuestDebateService, "issue_challenge", issue_with_test_adapters)
    container = build_container()
    async with container:
        intelligence = await container.get(GuestDebateAI)
        provider = AsyncMock()
        provider.complete.return_value = AIResult(
            content=" Доступ важен.\n Как оплатить рост числа мест? ",
            usage=AIUsage(input_tokens=200, cached_input_tokens=128, output_tokens=40),
        )
        intelligence.provider = provider
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)), base_url="http://test"
        ) as client:
            yield client, provider, fake_budget, rates, challenges


@pytest.mark.asyncio
async def test_guest_can_get_one_short_reply_without_an_account(guest_transport):
    client, provider, budget, rates, _ = guest_transport
    path = "/api/v1/guest/debate/reply"
    question = "Должно ли высшее образование быть бесплатным?"
    argument = "Образование должно быть доступно всем."
    invalid = await client.post(path, json={"question": question, "argument": " "})
    assert invalid.status_code == 422
    too_large = await client.post(
        path, json={"question": question, "argument": chr(0x1F331) * 1200}
    )
    assert too_large.status_code == 422
    assert too_large.json()["error"]["code"] == "guest_input_too_large"
    provider.complete.assert_not_awaited()

    response = await client.post(
        path,
        json={"question": question, "argument": f" {argument} "},
        headers={"X-Forwarded-For": "192.0.2.1"},
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "Доступ важен. Как оплатить рост числа мест?"}
    provider.complete.assert_awaited_once()
    assert rates.check_reply.await_args.args == ("127.0.0.1",)
    call = provider.complete.await_args
    assert call.kwargs["options"].max_tokens == 160
    prompt, opening, turn = call.args[0]
    assert prompt.role == "system"
    assert (opening.role, opening.content) == ("assistant", question)
    assert (turn.role, turn.content) == ("user", argument)
    assert budget.settle.await_args.args[-1] == 72 * 300 + 128 * 6 + 40 * 1200


async def test_guest_checks_adaptive_challenge_and_budget_before_ai(guest_transport):
    client, provider, budget, rates, challenges = guest_transport
    rates.needs_challenge.return_value = True
    budget.reserve.return_value = None
    path = "/api/v1/guest/debate/reply"
    body = {"question": "Вопрос", "argument": "Ответ"}

    escalated = await client.post(path, json=body)
    assert escalated.status_code == 403
    assert escalated.json()["error"]["code"] == "guest_challenge_required"
    budget.reserve.assert_not_awaited()

    denied = await client.post(path, json={**body, "proof": "test-proof"})
    assert denied.status_code == 429
    assert denied.json()["error"]["code"] == "guest_daily_budget_exhausted"
    challenges.verify_and_consume.assert_awaited_once_with("127.0.0.1", "test-proof")
    provider.complete.assert_not_awaited()


async def test_guest_keeps_reservation_when_provider_usage_is_unknown(guest_transport):
    client, provider, budget, _, _ = guest_transport
    provider.complete.side_effect = AITransientError()
    response = await client.post(
        "/api/v1/guest/debate/reply", json={"question": "Вопрос", "argument": "Ответ"}
    )
    assert response.status_code == 503
    budget.reserve.assert_awaited_once()
    budget.settle.assert_not_awaited()


async def test_guest_with_exhausted_budget_skips_issuing_altcha(guest_transport):
    client, provider, budget, rates, challenges = guest_transport
    budget.is_exhausted.return_value = True
    rates.needs_challenge.return_value = True

    response = await client.get("/api/v1/guest/debate/challenge")

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "guest_daily_budget_exhausted"
    rates.check_challenge.assert_awaited_once()
    challenges.issue.assert_not_awaited()
    provider.complete.assert_not_awaited()


async def test_guest_postgres_budget_is_atomic_and_halts_on_an_overrun(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "vibedebate_test")
    engine = create_engine(DatabaseSettings())
    schema = f"guest_test_{uuid4().hex}"
    try:
        async with engine.begin() as connection:
            await connection.execute(CreateSchema(schema))
            scoped = await connection.execution_options(schema_translate_map={None: schema})
            await scoped.run_sync(GuestDailySpend.__table__.create)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        budget = PostgresGuestBudgetRepository(async_sessionmaker(isolated))

        assert not await budget.is_exhausted(50)
        reservations = await gather(*(budget.reserve(10, 50) for _ in range(12)))
        admitted = [day for day in reservations if day is not None]
        assert len(admitted) == 5
        day = admitted[0]
        assert await budget.reserve(1, 50) is None
        assert await budget.is_exhausted(50)
        await budget.settle(day, 10, 3)
        assert not await budget.is_exhausted(50)
        assert await budget.reserve(7, 50) == day
        await budget.settle(day, 7, 8)
        assert await budget.reserve(1, 100) is None
        assert await budget.is_exhausted(100)
    finally:
        async with engine.begin() as connection:
            await connection.execute(DropSchema(schema, cascade=True, if_exists=True))
        await engine.dispose()


async def test_guest_altcha_is_bound_and_single_use_in_redis():
    async with Redis.from_url(CacheSettings().redis_url) as redis:
        repository = RedisGuestChallengeRepository(redis, f"guest-test:{uuid4()}")
        policy = GuestProtectionSettings(
            guest_altcha_signing_secret="a-test-only-secret-with-sufficient-length",
            guest_altcha_pbkdf2_iterations=1000,
            guest_altcha_minimum_trials=100,
            guest_altcha_maximum_trials=100,
        )
        challenge = GuestChallengeService(policy, repository)
        puzzle = await challenge.issue("192.0.2.1")
        solution = solve_challenge(puzzle)
        assert solution is not None
        proof = Payload(puzzle, solution).to_base64()

        with pytest.raises(GuestChallengeInvalidError):
            await challenge.verify_and_consume("192.0.2.2", proof)
        accepted = await gather(
            challenge.verify_and_consume("192.0.2.1", proof),
            challenge.verify_and_consume("192.0.2.1", proof),
            return_exceptions=True,
        )
        assert accepted.count(None) == 1
        assert sum(isinstance(item, GuestChallengeInvalidError) for item in accepted) == 1


async def test_guest_rate_windows_escalate_across_workers():
    url = CacheSettings().redis_url
    async with Redis.from_url(url) as redis:
        options = {
            "implementation": "redispy",
            "connection_pool": redis.connection_pool,
            "key_prefix": f"guest-test:{uuid4()}",
        }
        settings = GuestProtectionSettings(
            guest_reply_requests_per_ip_per_minute=2,
            guest_reply_requests_per_ip_per_rolling_day=20,
            guest_unverified_replies_per_ip_per_ten_minutes=1,
            guest_unverified_replies_global_per_minute=2,
        )
        first = RedisGuestRateLimits(MovingWindowRateLimiter(RedisStorage(url, **options)), settings)
        second = RedisGuestRateLimits(MovingWindowRateLimiter(RedisStorage(url, **options)), settings)
        assert await first.needs_challenge("one") is False
        assert await second.needs_challenge("one") is True
        assert await first.needs_challenge("two") is True
        await first.check_reply("one")
        await second.check_reply("one")
        with pytest.raises(GuestRateLimitedError):
            await first.check_reply("one")
        await second.check_reply("two")
