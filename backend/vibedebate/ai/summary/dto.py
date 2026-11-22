from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from vibedebate.ai.providers.dto import AIMessage


class SummaryClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal[
        "position",
        "argument",
        "objection",
        "common_ground",
        "concession",
        "open_question",
    ]
    speaker: Literal["user", "assistant", "both"]
    claim: str = Field(min_length=1, max_length=500)


class SummaryPoint(SummaryClaim):
    source_message_ids: list[str] = Field(min_length=1, max_length=3)


class GeneratedSummaryPoint(SummaryClaim):
    sources: list[int] = Field(min_length=1, max_length=3)


class ChatSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[SummaryPoint] = Field(min_length=1, max_length=12)
    current_focus: str = Field(min_length=1, max_length=500)


class GeneratedChatSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[GeneratedSummaryPoint] = Field(min_length=1, max_length=12)
    current_focus: str = Field(min_length=1, max_length=500)


class SummaryState(BaseModel):
    summary: ChatSummary
    covered_through_sequence_no: int
    version: int


@dataclass(frozen=True)
class SummaryInput:
    context: dict
    messages: list[dict]
    previous_summary: dict | None
    source_ids: tuple[str, ...]


@dataclass(frozen=True)
class ContextWindow:
    messages: list[AIMessage]
    state: SummaryState | None
