from pydantic import Field

from .base import EnvSettings


class GameSettings(EnvSettings):
    game_move_max_chars: int = Field(default=1200, ge=100, le=2000)
    game_lease_seconds: int = Field(default=600, ge=30)
