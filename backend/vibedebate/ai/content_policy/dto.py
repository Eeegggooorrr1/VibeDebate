from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from vibedebate.ai.providers.dto import AIUsage


class ContentRefusal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_blocked: Literal[True]


class AllowedContent(BaseModel):
    allowed: Literal[True]


@dataclass
class PolicyStreamState:
    pending: str = ""
    released: bool = False
    blocked: bool = False
    usage: AIUsage | None = None
