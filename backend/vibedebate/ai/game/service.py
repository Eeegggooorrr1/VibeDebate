import asyncio
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from vibedebate.ai.debates.exceptions import DebateSetupRejectedError
from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIGenerationOptions
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.schemas.responses.game import GameCard, GameRound, GameVerdict

from .config import GameAISettings
from .dto import (
    DeckDraft,
    GameOpening,
    GameReply,
    GameTopicReview,
    JudgeDecision,
    NormalizedGame,
)


@dataclass
class GameIntelligence:
    generation: StructuredGenerationService
    prompts: PromptRenderer
    retry: AIRetryService
    settings: GameAISettings

    async def check_topic(self, topic: str) -> None:
        review, _ = await self.generation.generate(
            GameTopicReview,
            self.prompts.render_template("tasks/game/topic_review.jinja"),
            {"topic": topic},
        )
        if not review.accepted:
            raise DebateSetupRejectedError("topic")

    async def decks(
        self, topic: str, player: str, opponent: str
    ) -> tuple[list[dict], list[dict]]:
        first, second = await asyncio.gather(
            self._deck(topic, player, opponent), self._deck(topic, opponent, player)
        )
        return first, second

    @retry_ai_operation
    async def _deck(
        self, topic: str, position: str, opposing_position: str
    ) -> list[dict]:
        draft, _ = await self.generation.generate(
            DeckDraft,
            self.prompts.render_template("tasks/game/deal.jinja"),
            {
                "topic": topic,
                "side_position": position,
                "opposing_position": opposing_position,
            },
        )
        return self._cards(draft.model_dump())

    @staticmethod
    def _cards(deck: dict[str, dict]) -> list[dict]:
        titles = {card["title"].casefold() for card in deck.values()}
        if len(titles) != len(deck):
            raise AIInvalidResponseError("The hand contains duplicate cards")
        return [
            GameCard(number=number, tactic=tactic, **card).model_dump()
            for number, (tactic, card) in enumerate(deck.items(), 1)
        ]

    @retry_ai_operation
    async def play(
        self, context: dict[str, Any], cards: list[dict] | None = None
    ) -> GameReply:
        task = self.prompts.render_template(
            "tasks/game/opponent.jinja",
            opening=cards is not None,
            max_words=self.settings.reply_words,
            max_chars=self.settings.reply_chars,
        )
        input_data = (
            {**context, "available_cards": cards} if cards is not None else context
        )
        reply, _ = await self.generation.generate(
            GameOpening if cards is not None else GameReply,
            task,
            input_data,
            options=AIGenerationOptions(temperature=self.settings.turn_temperature),
        )
        text = " ".join(reply.text.split())
        if (
            len(text) > self.settings.reply_chars
            or len(text.split()) > self.settings.reply_words
        ):
            raise AIInvalidResponseError("The opponent reply exceeds the game limits")
        if cards is not None and reply.card_number not in {
            card["number"] for card in cards
        }:
            raise AIInvalidResponseError("The opponent chose an unavailable card")
        return reply.model_copy(update={"text": text})


@dataclass
class GameJudge:
    generation: StructuredGenerationService
    prompts: PromptRenderer
    usage: AIUsageContext
    settings: GameAISettings

    async def decide(
        self,
        user_id: UUID,
        topic: str,
        player_position: str,
        opponent_position: str,
        rounds: list[GameRound],
        *,
        swap: bool
    ) -> GameVerdict:
        player, opponent = ("B", "A") if swap else ("A", "B")
        labels = {"player": player, "opponent": opponent}
        positions = dict(
            sorted({player: player_position, opponent: opponent_position}.items())
        )
        transcript = [
            {
                "argument": {"side": labels[item.initiator], "text": item.argument},
                "rebuttal": {
                    "side": opponent if item.initiator == "player" else player,
                    "text": item.rebuttal,
                },
            }
            for item in rounds
        ]
        options = AIGenerationOptions(temperature=self.settings.judge_temperature)
        base = {"topic": topic, "positions": positions}
        with self.usage.scope(user_id, "game_normalize"):
            normalized, _ = await self.generation.generate(
                NormalizedGame,
                self.prompts.render_template("tasks/game/normalize.jinja"),
                {**base, "rounds": transcript},
                options=options,
            )
        first, second = await asyncio.gather(
            self._vote(
                user_id,
                topic,
                player_position,
                opponent_position,
                rounds,
                normalized,
                player,
                opponent,
                options,
            ),
            self._vote(
                user_id,
                topic,
                player_position,
                opponent_position,
                rounds,
                normalized,
                opponent,
                player,
                options,
            ),
        )
        if first.winner == second.winner or first.winner == "draw":
            return first
        if second.winner == "draw":
            return second
        closest = min((first, second), key=lambda result: result.deciding_round)
        return GameVerdict(
            winner="draw",
            deciding_round=closest.deciding_round,
            reason="При повторной оценке того же спора судья по-разному взвесил решающие возражения. Устойчивого перевеса по итогам партии нет.",
            alternative=closest.alternative,
        )

    async def _vote(
        self,
        user_id: UUID,
        topic: str,
        player_position: str,
        opponent_position: str,
        rounds: list[GameRound],
        normalized: NormalizedGame,
        player: str,
        opponent: str,
        options: AIGenerationOptions,
    ) -> GameVerdict:
        labels = {"player": player, "opponent": opponent}
        neutral = [
            {
                "number": item.number,
                "argument": {"side": labels[item.initiator], "text": notes.argument},
                "rebuttal": {
                    "side": opponent if item.initiator == "player" else player,
                    "text": notes.rebuttal,
                },
            }
            for item, notes in zip(rounds, normalized.rounds, strict=True)
        ]
        with self.usage.scope(user_id, "game_judge"):
            result, _ = await self.generation.generate(
                JudgeDecision,
                self.prompts.render_template("tasks/game/judge.jinja"),
                {
                    "topic": topic,
                    "positions": dict(
                        sorted(
                            {
                                player: player_position,
                                opponent: opponent_position,
                            }.items()
                        )
                    ),
                    "rounds": neutral,
                },
                options=options,
            )
        return GameVerdict(
            winner={player: "player", opponent: "opponent", "draw": "draw"}[
                result.winner
            ],
            deciding_round=result.deciding_round,
            reason=self._public_text(result.reason, player, opponent),
            alternative=self._public_text(result.alternative, player, opponent),
        )

    @staticmethod
    def _public_text(value: str, player: str, opponent: str) -> str:
        names = {player: "игрок", opponent: "оппонент"}
        value = re.sub(
            r"\b((?i:стоит|стоило|нужно|следует|следовало)(?:\s+бы)?)"
            r"\s+(?:(?i:стороне)\s+)?([AB])\b",
            lambda match: f"{match[1]} {names[match[2]]}у",
            value,
        )
        return re.sub(
            r"\b(?:(?i:сторона)\s+)?([AB])\b",
            lambda match: (
                names[match[1]].capitalize() if match.start() == 0 else names[match[1]]
            ),
            value,
        )
