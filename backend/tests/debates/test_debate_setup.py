import json
from uuid import uuid4

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container
from tests.support.identity import token
from vibedebate.ai.providers.dto import AIResult
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import SeedSettings
from vibedebate.core.db import transaction
from vibedebate.core.di.game import GameProvider
from vibedebate.main import create_app


async def test_setup_refusals_do_not_create_debates(migrate_test_database):
    container, provider = build_debate_test_container(extra_providers=(GameProvider(),))
    try:
        factory = await container.get(async_sessionmaker[AsyncSession])
        async with transaction(factory) as session:
            await SeedService(session, SeedSettings()).load_data()

        headers = {"Authorization": f"Bearer {token(str(uuid4()))}"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
            headers=headers,
        ) as client:
            topic_id = (await client.get("/api/v1/games/topics")).json()[0]["id"]
            cases = [
                ("advanced", {"custom_topic": "жфжфжф", "user_position": "За"}, "topic"),
                ("advanced", {"topic_id": topic_id, "user_position": "жфжфжф"}, "user_position"),
                (
                    "basic",
                    {
                        "topic_id": topic_id,
                        "topic_title": "Стоит ли продлить школьные перемены?",
                        "user_position": "За продление",
                        "opponent_position": "Три носка из облака",
                    },
                    "opponent_position",
                ),
            ]
            for mode, payload, issue in cases:
                provider.complete.return_value = AIResult(content=json.dumps({"refusal": issue}))
                response = await client.post(f"/api/v1/debates/{mode}", json=payload)
                assert response.status_code == 422, response.text
                assert response.json()["error"]["code"] == f"debate_setup_{issue}"

            assert (await client.get("/api/v1/debates")).json() == []
            assert provider.complete.await_count == len(cases)
    finally:
        await container.close()
