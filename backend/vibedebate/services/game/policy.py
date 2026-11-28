from dataclasses import dataclass

from vibedebate.core.config.game import GameSettings
from vibedebate.core.exceptions import ConflictError, UnprocessableEntityError
from vibedebate.schemas.requests.game import GameMove
from vibedebate.schemas.responses.game import GameCard, GamePhase, GameRound


@dataclass(frozen=True)
class GamePolicy:
    settings: GameSettings

    @staticmethod
    def turn(rounds: list[GameRound], completed: bool = False) -> tuple[int, GamePhase]:
        if completed:
            return 4, "completed"
        if rounds and rounds[-1].rebuttal is None:
            last = rounds[-1]
            return last.number, (
                "opponent_rebuttal" if last.initiator == "player" else "player_rebuttal"
            )
        if len(rounds) == 4:
            return 4, "judging"
        number = len(rounds) + 1
        return number, "player_argument" if number % 2 else "opponent_argument"

    @staticmethod
    def available(
        cards: list[GameCard], rounds: list[GameRound], initiator: str
    ) -> list[GameCard]:
        used = {item.card_number for item in rounds if item.initiator == initiator}
        return [card for card in cards if card.number not in used]

    @staticmethod
    def already_played(rounds: list[GameRound], move: GameMove) -> bool:
        if move.round_number > len(rounds):
            return False
        previous = rounds[move.round_number - 1]
        if previous.initiator == "player":
            return (
                previous.argument == move.content
                and previous.card_number == move.card_number
            )
        return previous.rebuttal == move.content and move.card_number is None

    def play(
        self, rounds: list[GameRound], cards: list[GameCard], move: GameMove
    ) -> list[GameRound]:
        number, phase = self.turn(rounds)
        if number != move.round_number or phase not in {
            "player_argument",
            "player_rebuttal",
        }:
            raise ConflictError(
                code="game_turn_changed", message="This turn is no longer available"
            )
        if len(move.content) > self.settings.game_move_max_chars:
            raise UnprocessableEntityError(code="game_move_too_long")
        if phase == "player_rebuttal":
            if move.card_number is not None:
                raise UnprocessableEntityError(code="game_invalid_move")
            return [
                *rounds[:-1],
                rounds[-1].model_copy(update={"rebuttal": move.content}),
            ]
        card = next(
            (
                card
                for card in self.available(cards, rounds, "player")
                if card.number == move.card_number
            ),
            None,
        )
        if card is None:
            raise UnprocessableEntityError(code="game_card_unavailable")
        return [
            *rounds,
            self.open_round(number, "player", card, move.content),
        ]

    @staticmethod
    def open_round(number, initiator, card, text) -> GameRound:
        return GameRound(
            number=number,
            initiator=initiator,
            card_number=card.number,
            card_title=card.title,
            tactic=card.tactic,
            argument=text,
        )
