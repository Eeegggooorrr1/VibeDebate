import json
from datetime import datetime, timedelta, timezone
from random import Random
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container
from tests.support.identity import token
from vibedebate.ai.providers.dto import AIResult
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import SeedSettings
from vibedebate.core.config.automatic import AutomaticDebateSettings
from vibedebate.core.db import transaction
from vibedebate.main import create_app
from vibedebate.models.analysis import MessageAnalysis
from vibedebate.models.catalog import Topic
from vibedebate.models.debate import ChatMessage, Debate, DebateChat
from vibedebate.models.user import User
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.schemas.internal.automatic import AutomaticTopic
from vibedebate.services.debate.automatic_policy import (
    AutomaticTopicPolicy,
    PracticePolicy,
)


def test_reroll_reuses_only_as_many_topics_as_needed():
    settings = AutomaticDebateSettings()
    policy = AutomaticTopicPolicy(settings, PracticePolicy(settings))
    category_id = uuid4()
    topics = [
        AutomaticTopic(
            uuid4(), category_id, "Test", f"Topic {index}", "Description", ("A", "B")
        )
        for index in range(5)
    ]
    previous = {topic.id for topic in topics[:3]}

    options = policy.eligible(topics, previous, set(), Random(17))

    assert len(options) == 3
    assert len({topic.id for topic in options} & previous) == 1


@pytest.mark.asyncio
async def test_automatic_options_cold_start_adaptation_and_confirmation(
    migrate_test_database,
):
    container, provider = build_debate_test_container()
    contexts = []

    async def complete(messages, **kwargs):
        context = json.loads(messages[-1].content)
        contexts.append(context)
        if "topics" in context:
            candidates = sorted(
                context["topics"], key=lambda item: not item["preferred"]
            )
            distinct = {}
            for candidate in candidates:
                distinct.setdefault(candidate["category"], candidate)
            selected = list(distinct.values())[:3]
            selected.extend(item for item in candidates if item not in selected)
            value = {
                "options": [
                    {
                        "topic_number": number,
                        "user_position": f"Позиция {number}",
                        "opponent_position": f"Возражение {number}",
                    }
                    for number in (item["topic_number"] for item in selected[:3])
                ]
            }
        elif "fixed_opponent_position" in context:
            value = {
                "opponent_position": "Формулировка модели",
                "chats": [
                    {
                        "title": f"Возражение {n}",
                        "description": "Описание",
                        "seed_claim": "Начальный тезис",
                    }
                    for n in range(3)
                ],
            }
        else:
            value = {"allowed": True}
        return AIResult(content=json.dumps(value))

    provider.complete.side_effect = complete
    subject = str(uuid4())
    headers = {"Authorization": f"Bearer {token(subject)}"}
    factory = await container.get(async_sessionmaker[AsyncSession])
    user_id = None
    try:
        async with transaction(factory) as session:
            await SeedService(session, SeedSettings()).load_data()
            topic = await session.scalar(select(Topic).order_by(Topic.id))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
            headers=headers,
        ) as client:
            user_id = UUID((await client.get("/api/v1/me")).json()["id"])
            path = "/api/v1/debates/basic"
            response = await client.post(path + "/suggestions", json={})
            assert response.status_code == 200, response.text
            cold = response.json()
            assert (
                cold["difficulty"] == 1
                and len({option["topic_id"] for option in cold["options"]}) == 3
            )
            assert all(
                option["user_position"] != option["opponent_position"]
                for option in cold["options"]
            )
            assert (await client.get("/api/v1/debates")).json() == []
            provider.complete.assert_not_called()
            empty_skills = await client.get("/api/v1/me/skills")
            assert empty_skills.status_code == 200, empty_skills.text
            assert all(
                skill["score"] is None for skill in empty_skills.json()["dimensions"]
            )

            profile = await client.patch(
                "/api/v1/me/profile",
                json={
                    "display_name": "Tester",
                    "level": "beginner",
                    "goals": ["Логика"],
                    "interests": [str(topic.category_id)],
                    "preferred_difficulty": 1,
                },
            )
            assert profile.status_code == 200
            async with transaction(factory) as session:
                repo = DebateRepository(session)
                persona = await repo.get_available_opponent(None, 1)
                for index in range(2):
                    debate = await repo.insert_entity(
                        Debate(
                            user_id=user_id,
                            mode="advanced",
                            topic_id=topic.id,
                            topic_title=topic.title,
                            user_position="A",
                            opponent_position="B",
                        )
                    )
                    for level, score in [(1, 85), (2, 80), (3, 45)]:
                        chat = await repo.insert_entity(
                            DebateChat(
                                debate_id=debate.id,
                                user_id=user_id,
                                side="defense",
                                title="Practice",
                                description="",
                                seed_claim="Test",
                                user_role="defender",
                                opponent_persona_id=persona.id,
                                difficulty=level,
                            )
                        )
                        for sequence in range(1, 7):
                            message = await repo.insert_entity(
                                ChatMessage(
                                    chat_id=chat.id,
                                    sequence_no=sequence,
                                    role="user",
                                    content="Argument",
                                    generation_status="completed",
                                )
                            )
                            session.add(
                                MessageAnalysis(
                                    message_id=message.id,
                                    analysis_status="completed",
                                    is_substantive=True,
                                    overall_score=score,
                                    completed_at=datetime.now(timezone.utc)
                                    - timedelta(days=35 if sequence > 3 else 0),
                                    dimensions={
                                        "logical_validity": {
                                            "applicable": True,
                                            "score": 2 if sequence > 3 else 3,
                                        },
                                        "evidence_quality": {
                                            "applicable": False,
                                            "score": None,
                                        },
                                    },
                                )
                            )
            excluded = {option["topic_id"] for option in cold["options"]}
            response = await client.post(
                path + "/suggestions", json={"excluded_topic_ids": sorted(excluded)}
            )
            assert response.status_code == 200, response.text
            warm = response.json()
            assert warm["difficulty"] == 2 and len(warm["options"]) == 3
            assert excluded.isdisjoint(option["topic_id"] for option in warm["options"])
            assert len(contexts[0]["topics"]) == 12 and contexts[0]["goals"] == [
                "Логика"
            ]
            assert len((await client.get("/api/v1/debates")).json()) == 2
            assert len({option["category"] for option in warm["options"]}) == 3
            assert {option["category"] for option in warm["options"]} & {
                candidate["category"]
                for candidate in contexts[0]["topics"]
                if candidate["preferred"]
            }

            skills = await client.get("/api/v1/me/skills")
            assert skills.status_code == 200, skills.text
            report = skills.json()
            logical = next(
                skill
                for skill in report["dimensions"]
                if skill["key"] == "logical_validity"
            )
            assert (logical["score"], logical["change"], logical["answers"]) == (
                75,
                25,
                18,
            )
            evidence = next(
                skill
                for skill in report["dimensions"]
                if skill["key"] == "evidence_quality"
            )
            assert (evidence["score"], evidence["answers"]) == (None, 0)
            category = next(
                row
                for row in report["categories"]
                if row["category_id"] == str(topic.category_id)
            )
            assert (
                category["state"] == "practice"
                and category["interested"]
                and category["can_train"]
            )
            assert (category["answers"], category["debates"]) == (36, 2)

            draft = dict(
                topic_id=warm["options"][0]["topic_id"],
                topic_title="Исправленная тема",
                user_position="Исправленный довод",
                opponent_position="Исправленное возражение",
            )
            result = await client.post(path, json=draft)
            assert result.status_code == 201, result.text
            created = result.json()
            assert created["mode"] == "basic"
            assert all(created[key] == value for key, value in draft.items())
            assert len(created["chats"]) == 3
            assert all(
                chat["difficulty"] == 2
                and chat["opponent_persona_id"] == str(persona.id)
                for chat in created["chats"]
            )
            assert contexts[1]["fixed_opponent_position"] == draft["opponent_position"]
            chat = await client.post(
                f"/api/v1/debates/{created['id']}/chats",
                json={
                    "side": "attack",
                    "difficulty": 3,
                    "opponent_persona_id": str(uuid4()),
                },
            )
            assert chat.status_code == 201, chat.text
            assert chat.json()["difficulty"] == 2 and chat.json()[
                "opponent_persona_id"
            ] == str(persona.id)

            focused = await client.post(
                path + "/suggestions", json={"category_id": str(topic.category_id)}
            )
            assert focused.status_code == 200, focused.text
            assert {option["category"] for option in focused.json()["options"]} == {
                category["name"]
            }
    finally:
        if user_id:
            async with transaction(factory) as session:
                await session.execute(delete(User).where(User.id == user_id))
        await container.close()
