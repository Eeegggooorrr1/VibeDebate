from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, StrictBool

from vibedebate.ai.providers.dto import AIChunk, AISource


class OpponentChunk(AIChunk):
    user_victory: bool = False


class SearchDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: StrictBool


@dataclass(frozen=True)
class SearchEvidence:
    text: str
    sources: list[AISource]
