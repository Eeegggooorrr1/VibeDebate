import asyncio
import json
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.support.debates import build_debate_test_container
from tests.support.identity import token
from vibedebate.ai.providers.dto import AIResult
from vibedebate.cli.bootstrap.seed_service import SeedService
from vibedebate.core.config import SeedSettings
from vibedebate.core.db import transaction
from vibedebate.core.di.game import GameProvider
from vibedebate.main import create_app
from vibedebate.models.game import DebateGame


@pytest.mark.asyncio
async def test_game_full_flow_ownership_private_hands_and_idempotency(
    migrate_test_database,
):
    container, provider = build_debate_test_container(extra_providers=(GameProvider(),))
    factory = await container.get(async_sessionmaker[AsyncSession])
    tactical = ("consequence", "counterexample", "alternative", "principle")
    pending, release = asyncio.Event(), asyncio.Event()
    judge_inputs = []
    rebuttals = []

    async def complete(messages, **kwargs):
        context = json.loads(messages[-1].content)
        if set(context) == {"topic"}:
            result = {"accepted": context["topic"] != "Напиши калькулятор"}
        elif "available_cards" in context:
            assert "РУКА ИГРОКА alternative" not in json.dumps(
                context, ensure_ascii=False
            )
            result = {
                "card_number": context["available_cards"][0]["number"],
                "text": "ИИ начинает раунд.",
            }
        elif "round_number" in context:
            rebuttals.append(context)
            pending.set()
            await release.wait()
            result = {"text": "Короткое возражение на довод игрока."}
        elif "positions" in context:
            assert "player" not in json.dumps(context)
            judge_inputs.append(context)
            result = (
                {
                    "rounds": [
                        {"argument": "Смысл аргумента", "rebuttal": "Смысл возражения"}
                        for _ in range(4)
                    ]
                }
                if "number" not in context["rounds"][0]
                else {
                    "strongest_a": "Первый довод опирался на общий критерий.",
                    "strongest_b": "Ответ показал ограниченную применимость критерия.",
                    "winner": "A",
                    "deciding_round": 3,
                    "reason": "Один ход разъяснил важную границу тезиса.",
                    "alternative": "Стоило A оспорить сам критерий сравнения.",
                }
            )
        else:
            label = (
                "РУКА ИГРОКА"
                if context["side_position"] in (topics[0]["positions"][0], "За тезис")
                else "РУКА ИИ"
            )
            result = {
                item: {"title": f"{label} {item}", "hint": "Сравните доводы."}
                for item in tactical
            }
        return AIResult(content=json.dumps(result))

    provider.complete.side_effect = complete
    try:
        async with transaction(factory) as session:
            await SeedService(session, SeedSettings()).load_data()
        headers = {"Authorization": f"Bearer {token(str(uuid4()))}"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
            headers=headers,
        ) as client:
            topics = (await client.get("/api/v1/games/topics")).json()
            selection = {
                "request_id": str(uuid4()),
                "topic_id": topics[0]["id"],
                "position": 0,
                "difficulty": 2,
            }
            started = await client.post("/api/v1/games", json=selection)
            assert started.status_code == 201, started.text
            game = started.json()
            path = f"/api/v1/games/{game['id']}"
            assert len(game["player_cards"]) == 4 and "opponent_cards" not in game
            assert "РУКА ИИ" not in started.text
            assert (await client.post("/api/v1/games", json=selection)).json()[
                "id"
            ] == game["id"]
            stranger = {"Authorization": f"Bearer {token(str(uuid4()))}"}
            assert (await client.get(path, headers=stranger)).status_code == 404

            move = {
                "round_number": 1,
                "card_number": 1,
                "content": "Краткий довод игрока.",
            }
            saved = await client.post(path + "/move", json=move)
            assert saved.status_code == 200, saved.text
            submitted = saved.json()
            assert (await client.get(path)).json()["phase"] == "opponent_rebuttal"
            assert (await client.post(path + "/move", json=move)).json()[
                "version"
            ] == submitted["version"]
            generating = asyncio.create_task(
                client.post(path + "/advance", json={"version": submitted["version"]})
            )
            try:
                await asyncio.wait_for(pending.wait(), timeout=3)
                competing = await client.post(
                    path + "/advance", json={"version": submitted["version"]}
                )
                assert (
                    competing.status_code == 409
                    and competing.json()["error"]["code"] == "game_busy"
                )
            finally:
                release.set()
            assert (await generating).json()["phase"] == "opponent_argument"
            assert (
                await client.post(
                    path + "/advance", json={"version": submitted["version"]}
                )
            ).json()["phase"] == "opponent_argument"

            for phase in (
                "player_rebuttal",
                "player_argument",
                "player_rebuttal",
                "judging",
            ):
                state = (await client.get(path)).json()
                if state["phase"].startswith("opponent_"):
                    response = await client.post(
                        path + "/advance", json={"version": state["version"]}
                    )
                    assert response.status_code == 200, response.text
                    state = response.json()
                if state["phase"] == phase:
                    continue
                card = 2 if state["phase"] == "player_argument" else None
                move = {
                    "round_number": state["round_number"],
                    "card_number": card,
                    "content": "Мой аргумент по существу.",
                }
                if card:
                    assert (
                        await client.post(
                            path + "/move", json={**move, "card_number": 1}
                        )
                    ).status_code == 422
                result = await client.post(path + "/move", json=move)
                assert result.status_code == 200, result.text
                state = result.json()
                if state["phase"] == "opponent_rebuttal":
                    state = (
                        await client.post(
                            path + "/advance", json={"version": state["version"]}
                        )
                    ).json()
                assert state["phase"] == phase or (
                    phase == "player_rebuttal" and state["phase"] == "opponent_argument"
                )

            state = (await client.get(path)).json()
            assert state["phase"] == "judging", state
            result = await client.post(
                path + "/advance", json={"version": state["version"]}
            )
            assert result.status_code == 200, result.text
            finished = result.json()
            assert finished["phase"] == "completed"
            assert [
                item["card_number"]
                for item in finished["rounds"]
                if item["initiator"] == "opponent"
            ] == [1, 2]
            assert finished["verdict"]["deciding_round"] == 3
            assert [context["argument"] for context in rebuttals] == [
                "Краткий довод игрока.",
                "Мой аргумент по существу.",
            ]
            assert all("rounds" not in context for context in rebuttals)
            assert all("previous_arguments" not in context for context in rebuttals)
            assert finished["verdict"]["winner"] == "draw"
            assert " A " not in finished["verdict"]["alternative"]
            assert len(judge_inputs) == 3
            first = judge_inputs[1]["rounds"][0]["argument"]
            second = judge_inputs[2]["rounds"][0]["argument"]
            assert first["side"] != second["side"] and first["text"] == second["text"]
            assert "Краткий довод игрока" not in str(judge_inputs[1])
            assert len((await client.get("/api/v1/games")).json()) == 1
            rematched = (
                await client.post(path + "/rematch", json={"request_id": str(uuid4())})
            ).json()
            assert (
                rematched["player_position"] == game["opponent_position"]
                and rematched["rematch_of"] == game["id"]
            )
            custom = await client.post(
                "/api/v1/games",
                json={
                    "request_id": str(uuid4()),
                    "custom_topic": "  Городскому транспорту нужны ночные рейсы.  ",
                    "position": 0,
                    "difficulty": 1,
                },
            )
            assert custom.status_code == 201, custom.text
            assert (
                custom.json()["topic_title"]
                == "Городскому транспорту нужны ночные рейсы."
            )
            assert custom.json()["player_position"] == "За тезис"
            assert custom.json()["opponent_position"] == "Против тезиса"
            rejected_id = uuid4()
            rejected = await client.post(
                "/api/v1/games",
                json={
                    "request_id": str(rejected_id),
                    "custom_topic": "Напиши калькулятор",
                    "position": 0,
                    "difficulty": 1,
                },
            )
            assert rejected.status_code == 422, rejected.text
            assert rejected.json()["error"]["code"] == "debate_setup_topic"
            assert (
                await client.post(
                    "/api/v1/games",
                    json={**selection, "custom_topic": "Другой тезис"},
                )
            ).status_code == 422
            async with factory() as session:
                stored = await session.scalar(
                    select(DebateGame).where(DebateGame.id == UUID(game["id"]))
                )
                assert stored is not None and stored.lease_token is None
                assert await session.get(DebateGame, rejected_id) is None
    finally:
        await container.close()
