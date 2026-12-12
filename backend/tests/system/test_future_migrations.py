import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.core.config import DatabaseSettings
from vibedebate.core.db import create_engine
from vibedebate.repositories.accounts.questionnaire import UserQuestionnaireRepository
from vibedebate.schemas.requests.user import ProfileUpdate

FUTURE_BASE_REVISION = "85498196512"


@asynccontextmanager
async def database_session():
    engine = create_engine(DatabaseSettings())
    try:
        async with AsyncSession(engine) as session, session.begin():
            yield session
    finally:
        await engine.dispose()


def test_future_head_can_round_trip_to_branch_point(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "vibedebate_test")
    config = Config("alembic.ini")
    user_id, original_category, new_category = uuid4(), uuid4(), uuid4()

    async def create_legacy_profile():
        async with database_session() as session:
            await session.execute(
                text("""
                    INSERT INTO users (id, keycloak_sub, level, goals, preferences,
                                       preferred_difficulty, onboarding_completed)
                    VALUES (:id, :subject, 'beginner', '["logic"]', '{"display":"compact"}', 1, true)
                """),
                {"id": user_id, "subject": str(user_id)},
            )
            await session.execute(
                text(
                    "INSERT INTO topic_categories (id, slug, name) VALUES (:id, :slug, 'Test')"
                ),
                [
                    {"id": category, "slug": str(category)}
                    for category in (original_category, new_category)
                ],
            )
            await session.execute(
                text(
                    "INSERT INTO user_interests (user_id, topic_category_id) VALUES (:id, :category)"
                ),
                {"id": user_id, "category": original_category},
            )

    async def edit_with_future_schema():
        async with database_session() as session:
            repository = UserQuestionnaireRepository(session)
            before = await repository.read(user_id)
            assert before.onboarding_completed and before.level == "beginner"
            assert before.interests == [original_category] and before.goals == ["logic"]
            await repository.save(
                user_id,
                ProfileUpdate(
                    display_name="Tester",
                    level="advanced",
                    goals=["rebuttal"],
                    interests=[new_category],
                    preferred_difficulty=3,
                ),
            )

    async def assert_legacy_schema():
        async with database_session() as session:
            row = (
                await session.execute(
                    text("""
                        SELECT level, goals, preferences, preferred_difficulty, onboarding_completed
                        FROM users WHERE id = :id
                    """),
                    {"id": user_id},
                )
            ).one()
            assert tuple(row) == (
                "advanced",
                ["rebuttal"],
                {"display": "compact"},
                3,
                True,
            )
            assert (
                await session.scalar(
                    text(
                        "SELECT topic_category_id FROM user_interests WHERE user_id = :id"
                    ),
                    {"id": user_id},
                )
                == new_category
            )
            assert (
                await session.scalar(text("SELECT to_regclass('user_questionnaires')"))
                is None
            )
            assert (
                await session.scalar(text("SELECT to_regclass('debate_games')")) is None
            )
            assert (
                await session.scalar(text("SELECT to_regclass('guest_daily_spend')")) is None
            )

    async def clear_fixture():
        async with database_session() as session:
            await session.execute(
                text("DELETE FROM users WHERE id = :id"), {"id": user_id}
            )
            await session.execute(
                text("DELETE FROM topic_categories WHERE id IN (:first, :second)"),
                {"first": original_category, "second": new_category},
            )

    command.upgrade(config, "head")
    command.downgrade(config, FUTURE_BASE_REVISION)
    try:
        asyncio.run(create_legacy_profile())
        command.upgrade(config, "head")
        asyncio.run(edit_with_future_schema())
        command.downgrade(config, FUTURE_BASE_REVISION)
        asyncio.run(assert_legacy_schema())
    finally:
        asyncio.run(clear_fixture())
        command.upgrade(config, "head")
