from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.content_policy.checks import ContentCheckService
from vibedebate.ai.game.service import GameIntelligence, GameJudge
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.core.config.game import GameSettings
from vibedebate.core.db import transaction
from vibedebate.core.exceptions import ConflictError, NotFoundError
from vibedebate.models.enums import UserStatus
from vibedebate.models.game import DebateGame
from vibedebate.repositories.debates.automatic import AutomaticDebateRepository
from vibedebate.repositories.games.repository import GameRepository
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.repositories.accounts.user import UserRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.requests.game import GameCreate, GameMove
from vibedebate.schemas.responses.game import (
    GameCard,
    GameDetail,
    GamePhase,
    GameRound,
    GameSummary,
    GameTopic,
)
from vibedebate.services.usage import UsageQuota
from vibedebate.services.user.exceptions import UserBlockedError, UserDeletedError

from .policy import GamePolicy


@dataclass
class GameService:
    factory: async_sessionmaker[AsyncSession]
    intelligence: GameIntelligence
    judge: GameJudge
    usage: AIUsageContext
    quota: UsageQuota
    checks: ContentCheckService
    settings: GameSettings
    policy: GamePolicy

    async def list_game_topics(self) -> list[GameTopic]:
        async with self.factory() as session:
            topics = await AutomaticDebateRepository(session).list_basic_debate_topics()
        return [
            GameTopic(
                id=topic.id,
                title=topic.title,
                category=topic.category,
                positions=topic.positions[:2],
            )
            for topic in sorted(topics, key=lambda item: (item.category, item.title))
        ]

    async def list_recent_games(
        self, current: CurrentUser, limit: int, offset: int
    ) -> list[GameSummary]:
        async with transaction(self.factory) as session:
            return await GameRepository(session).list_recent_games(
                await self._resolve_player_id(session, current), limit, offset
            )

    async def get_game_detail(self, current: CurrentUser, game_id: UUID) -> GameDetail:
        async with transaction(self.factory) as session:
            return self._build_game_detail(
                await GameRepository(session).get_owned_game(
                    await self._resolve_player_id(session, current), game_id
                )
            )

    async def create_game(self, current: CurrentUser, request: GameCreate) -> GameDetail:
        async with transaction(self.factory) as session:
            owner = await self._resolve_player_id(session, current)
            existing = await GameRepository(session).find_owned_game(owner, request.request_id)
            if existing:
                return self._build_game_detail(existing)
            if request.custom_topic is not None:
                title = request.custom_topic
                positions = ("За тезис", "Против тезиса")
            else:
                topics = await AutomaticDebateRepository(session).list_basic_debate_topics(
                    request.topic_id
                )
                if not topics:
                    raise NotFoundError(code="game_topic_unavailable")
                title, positions = topics[0].title, topics[0].positions
            await self.quota.require(UsageRepository(session), owner)
        if request.custom_topic is not None:
            with self.usage.scope(owner, "game_moderation"):
                await self.checks.check({"topic": title})
            with self.usage.scope(owner, "game_topic_check"):
                await self.intelligence.check_topic(title)
        return await self._generate_and_save_game(
            owner,
            request.request_id,
            title,
            positions[request.position],
            positions[1 - request.position],
            request.difficulty,
        )

    async def create_rematch(
        self, current: CurrentUser, game_id: UUID, request_id: UUID
    ) -> GameDetail:
        async with transaction(self.factory) as session:
            owner = await self._resolve_player_id(session, current)
            repo = GameRepository(session)
            previous = await repo.get_owned_game(owner, game_id)
            existing = await repo.find_owned_game(owner, request_id)
            if existing:
                if existing.rematch_of != game_id:
                    raise ConflictError(code="game_request_reused")
                return self._build_game_detail(existing)
            if previous.verdict is None:
                raise ConflictError(code="game_turn_changed")
            await self.quota.require(UsageRepository(session), owner)
        return await self._generate_and_save_game(
            owner,
            request_id,
            previous.topic_title,
            previous.opponent_position,
            previous.player_position,
            previous.difficulty,
            rematch_of=game_id,
        )

    async def _generate_and_save_game(
        self,
        owner: UUID,
        request_id: UUID,
        topic: str,
        player: str,
        opponent: str,
        difficulty: int,
        *,
        rematch_of: UUID | None = None,
    ) -> GameDetail:
        with self.usage.scope(owner, "game_deck"):
            player_cards, opponent_cards = await self.intelligence.decks(
                topic, player, opponent
            )
        async with transaction(self.factory) as session:
            game = await GameRepository(session).insert_game(
                owner,
                request_id,
                topic_title=topic,
                player_position=player,
                opponent_position=opponent,
                difficulty=difficulty,
                rematch_of=rematch_of,
                player_cards=player_cards,
                opponent_cards=opponent_cards,
            )
            return self._build_game_detail(game)

    async def submit_player_move(
        self, current: CurrentUser, game_id: UUID, move: GameMove
    ) -> GameDetail:
        if self.checks.policy.rules():
            async with transaction(self.factory) as session:
                owner = await self._resolve_player_id(session, current)
                game = await GameRepository(session).get_owned_game(owner, game_id)
                rounds = self._deserialize_rounds(game)
                if self.policy.already_played(rounds, move):
                    return self._build_game_detail(game)
                self.policy.play(rounds, self._deserialize_cards(game.player_cards), move)
                await self.quota.require(UsageRepository(session), owner)
            with self.usage.scope(owner, "game_moderation"):
                await self.checks.check(
                    {"topic": game.topic_title, "move": move.content}
                )
        async with transaction(self.factory) as session:
            repo = GameRepository(session)
            game = await repo.get_owned_game(
                await self._resolve_player_id(session, current), game_id, locked=True
            )
            rounds = self._deserialize_rounds(game)
            if not self.policy.already_played(rounds, move):
                repo.save_rounds(
                    game, self.policy.play(rounds, self._deserialize_cards(game.player_cards), move)
                )
            return self._build_game_detail(game)

    async def advance_game_turn(
        self, current: CurrentUser, game_id: UUID, version: int
    ) -> GameDetail:
        token = uuid4()
        async with transaction(self.factory) as session:
            owner = await self._resolve_player_id(session, current)
            repo = GameRepository(session)
            game = await repo.get_owned_game(owner, game_id, locked=True)
            rounds = self._deserialize_rounds(game)
            number, phase = self.policy.turn(rounds, game.verdict is not None)
            if game.version != version or phase not in {
                "opponent_argument",
                "opponent_rebuttal",
                "judging",
            }:
                return self._build_game_detail(game)
            now = datetime.now(timezone.utc)
            if game.lease_until and game.lease_until > now:
                raise ConflictError(
                    code="game_busy", message="The opponent is still preparing the move"
                )
            await self.quota.require(UsageRepository(session), owner)
            repo.reserve_game_update(
                game, token, now + timedelta(seconds=self.settings.game_lease_seconds)
            )
        try:
            if phase == "judging":
                verdict = await self.judge.decide(
                    owner,
                    game.topic_title,
                    game.player_position,
                    game.opponent_position,
                    rounds,
                    swap=bool(game.id.int & 1),
                )
            else:
                rounds = await self._generate_opponent_move(game, rounds, number, phase)
        except BaseException:
            async with transaction(self.factory) as session:
                repo = GameRepository(session)
                if locked := await repo.find_owned_game(owner, game_id, locked=True):
                    repo.release_game_update(locked, token)
            raise
        async with transaction(self.factory) as session:
            repo = GameRepository(session)
            locked = await repo.get_owned_game(owner, game_id, locked=True)
            if repo.release_game_update(locked, token):
                if phase == "judging":
                    repo.save_verdict(locked, verdict)
                else:
                    repo.save_rounds(locked, rounds)
            return self._build_game_detail(locked)

    async def _generate_opponent_move(
        self, game: DebateGame, rounds: list[GameRound], number: int, phase: GamePhase
    ) -> list[GameRound]:
        context = {
            "topic": game.topic_title,
            "other_position": game.player_position,
            "your_position": game.opponent_position,
            "difficulty": game.difficulty,
            "round_number": number,
        }
        with self.usage.scope(game.user_id, "game_turn"):
            if phase == "opponent_argument":
                context["previous_arguments"] = [
                    item.argument for item in rounds if item.initiator == "opponent"
                ]
                available = self.policy.available(
                    self._deserialize_cards(game.opponent_cards), rounds, "opponent"
                )
                reply = await self.intelligence.play(
                    context, [card.model_dump() for card in available]
                )
                card = next(
                    card for card in available if card.number == reply.card_number
                )
                return [
                    *rounds,
                    self.policy.open_round(number, "opponent", card, reply.text),
                ]
            reply = await self.intelligence.play(
                {**context, "argument": rounds[-1].argument}
            )
        return [*rounds[:-1], rounds[-1].model_copy(update={"rebuttal": reply.text})]

    @staticmethod
    async def _resolve_player_id(session: AsyncSession, current: CurrentUser) -> UUID:
        user = await UserRepository(session).get_or_create_user(
            current.subject, current.display_name
        )
        if user.status == UserStatus.DELETED:
            raise UserDeletedError()
        if user.status == UserStatus.BANNED:
            raise UserBlockedError()
        return user.id

    @staticmethod
    def _deserialize_rounds(game: DebateGame) -> list[GameRound]:
        return [GameRound.model_validate(item) for item in game.rounds]

    @staticmethod
    def _deserialize_cards(values: list[dict]) -> list[GameCard]:
        return [GameCard.model_validate(value) for value in values]

    def _build_game_detail(self, game: DebateGame) -> GameDetail:
        rounds = self._deserialize_rounds(game)
        number, phase = self.policy.turn(rounds, game.verdict is not None)
        return GameDetail(
            id=game.id,
            topic_title=game.topic_title,
            player_position=game.player_position,
            opponent_position=game.opponent_position,
            difficulty=game.difficulty,
            player_cards=self._deserialize_cards(game.player_cards),
            rounds=rounds,
            phase=phase,
            round_number=number,
            updated_at=game.updated_at,
            completed=game.verdict is not None,
            version=game.version,
            move_limit=self.settings.game_move_max_chars,
            verdict=game.verdict,
            rematch_of=game.rematch_of,
        )
