from dataclasses import dataclass


@dataclass(frozen=True)
class OpponentSettings:
    marker_format: str = "[[VD_VICTORY_{token}]]"
    marker_bytes: int = 16
