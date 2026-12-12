from dataclasses import dataclass


@dataclass(frozen=True)
class OpponentSettings:
    search_evidence_max_output_tokens: int = 640
    marker_format: str = "[[VD_VICTORY_{token}]]"
    marker_bytes: int = 16
