from abc import ABC, abstractmethod
from typing import Any

from vibedebate.ai.providers.dto import AIUsage

from .dto import DebatePlan, ChatSeed, ChatSuggestion


class DebateIntelligence(ABC):
    @abstractmethod
    async def check_content(self, context: dict[str, Any]) -> None: ...
    @abstractmethod
    async def plan(
        self,
        context: dict[str, Any],
    ) -> tuple[DebatePlan, AIUsage]: ...

    @abstractmethod
    async def seed(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSeed, AIUsage]: ...

    @abstractmethod
    async def suggest(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSuggestion, AIUsage]: ...
