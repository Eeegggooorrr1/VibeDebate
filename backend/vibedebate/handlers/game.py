from typing import Annotated
from uuid import UUID

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Query

from vibedebate.core.auth.annotations import AuthenticatedUser
from vibedebate.schemas.requests.game import (
    GameAdvance,
    GameCreate,
    GameMove,
    GameRematch,
)
from vibedebate.schemas.responses.game import GameDetail, GameSummary, GameTopic
from vibedebate.services.game.service import GameService

router = APIRouter(prefix="/api/v1/games", route_class=DishkaRoute, tags=["games"])


@router.get("/topics")
async def game_topics(
    user: AuthenticatedUser, service: FromDishka[GameService]
) -> list[GameTopic]:
    return await service.list_game_topics()


@router.get("")
async def list_games(
    user: AuthenticatedUser,
    service: FromDishka[GameService],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[GameSummary]:
    return await service.list_recent_games(user, limit, offset)


@router.post("", status_code=201)
async def create_game(
    body: GameCreate, user: AuthenticatedUser, service: FromDishka[GameService]
) -> GameDetail:
    return await service.create_game(user, body)


@router.get("/{game_id}")
async def game_detail(
    game_id: UUID, user: AuthenticatedUser, service: FromDishka[GameService]
) -> GameDetail:
    return await service.get_game_detail(user, game_id)


@router.post("/{game_id}/move")
async def play_move(
    game_id: UUID,
    body: GameMove,
    user: AuthenticatedUser,
    service: FromDishka[GameService],
) -> GameDetail:
    return await service.submit_player_move(user, game_id, body)


@router.post("/{game_id}/advance")
async def advance_game(
    game_id: UUID,
    body: GameAdvance,
    user: AuthenticatedUser,
    service: FromDishka[GameService],
) -> GameDetail:
    return await service.advance_game_turn(user, game_id, body.version)


@router.post("/{game_id}/rematch", status_code=201)
async def rematch_game(
    game_id: UUID,
    body: GameRematch,
    user: AuthenticatedUser,
    service: FromDishka[GameService],
) -> GameDetail:
    return await service.create_rematch(user, game_id, body.request_id)
