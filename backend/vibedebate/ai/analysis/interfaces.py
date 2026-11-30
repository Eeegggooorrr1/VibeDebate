from abc import ABC, abstractmethod

from vibedebate.ai.providers.dto import AIMessage

from .dto import AnalysisResult


class MessageAnalyzer(ABC):
    @abstractmethod
    async def evaluate_message(
        self,
        messages: list[AIMessage],
    ) -> AnalysisResult: ...
