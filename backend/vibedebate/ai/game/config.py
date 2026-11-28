from dataclasses import dataclass


@dataclass(frozen=True)
class GameAISettings:
    reply_words: int = 70
    reply_chars: int = 480
    turn_temperature: float = 0.35
    judge_temperature: float = 0
