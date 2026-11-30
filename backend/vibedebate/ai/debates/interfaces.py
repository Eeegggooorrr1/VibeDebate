from abc import ABC, abstractmethod
from typing import Any

from vibedebate.ai.providers.dto import AIUsage

from .dto import DebatePlan, ChatSeed, ChatSuggestion


class DebateIntelligence(ABC):
    @abstractmethod
    async def check_content(self, context: dict[str, Any]) -> None: ...

    @abstractmethod
    async def check_subtopic(self, context: dict[str, Any]) -> None: ...

    @abstractmethod
    async def generate_debate_plan(
        self,
        context: dict[str, Any],
    ) -> tuple[DebatePlan, AIUsage]: ...

    @abstractmethod
    async def generate_chat_seed(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSeed, AIUsage]: ...

    @abstractmethod
    async def generate_chat_subtopic(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSuggestion, AIUsage]: ...
