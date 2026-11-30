from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.core.exceptions import NotFoundError
from vibedebate.models.game import DebateGame
from vibedebate.schemas.responses.game import GameRound, GameSummary, GameVerdict


@dataclass
class GameRepository:
    session: AsyncSession

    async def find_owned_game(
        self, user_id: UUID, game_id: UUID, *, locked: bool = False
    ) -> DebateGame | None:
        query = select(DebateGame).where(
            DebateGame.id == game_id, DebateGame.user_id == user_id
        )
        return await self.session.scalar(query.with_for_update() if locked else query)

    async def get_owned_game(
        self, user_id: UUID, game_id: UUID, *, locked: bool = False
    ) -> DebateGame:
        game = await self.find_owned_game(user_id, game_id, locked=locked)
        if game is None:
            raise NotFoundError(code="game_not_found")
        return game

    async def list_recent_games(
        self, user_id: UUID, limit: int, offset: int
    ) -> list[GameSummary]:
        query = (
            select(
                DebateGame.id,
                DebateGame.topic_title,
                DebateGame.player_position,
                DebateGame.updated_at,
                DebateGame.verdict.is_not(None).label("completed"),
            )
            .where(DebateGame.user_id == user_id)
            .order_by(DebateGame.updated_at.desc(), DebateGame.id)
            .limit(limit)
            .offset(offset)
        )
        return [
            GameSummary(**row) for row in (await self.session.execute(query)).mappings()
        ]

    async def insert_game(self, user_id: UUID, game_id: UUID, **values) -> DebateGame:
        await self.session.execute(
            insert(DebateGame)
            .values(id=game_id, user_id=user_id, **values)
            .on_conflict_do_nothing(index_elements=[DebateGame.id])
        )
        return await self.get_owned_game(user_id, game_id)

    @staticmethod
    def reserve_game_update(game: DebateGame, token: UUID, until: datetime) -> None:
        game.lease_token = token
        game.lease_until = until

    @staticmethod
    def release_game_update(game: DebateGame, token: UUID) -> bool:
        if game.lease_token != token:
            return False
        game.lease_token = None
        game.lease_until = None
        return True

    @staticmethod
    def save_rounds(game: DebateGame, rounds: list[GameRound]) -> None:
        game.rounds = [item.model_dump(mode="json") for item in rounds]
        game.version += 1

    @staticmethod
    def save_verdict(game: DebateGame, verdict: GameVerdict) -> None:
        game.verdict = verdict.model_dump()
        game.version += 1
