from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from vibedebate.ai.providers.dto import AIGenerationOptions, AIStreamOptions

from .dto import AIMessage, AIResult, AIChunk


class AIProvider(ABC):
    @abstractmethod
    async def complete(
        self,
        messages: list[AIMessage],
        *,
        json_output: bool = False,
        options: AIGenerationOptions | None = None,
    ) -> AIResult: ...

    @abstractmethod
    def stream(
        self,
        messages: list[AIMessage],
        *,
        options: AIStreamOptions | None = None,
    ) -> AsyncIterator[AIChunk]: ...
