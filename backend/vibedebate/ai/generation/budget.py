from dataclasses import dataclass

from vibedebate.ai.providers.dto import AIMessage

from .config import GenerationSettings
from .exceptions import ContextLimitExceededError


@dataclass
class ContextBudgetPolicy:
    settings: GenerationSettings

    def check(self, messages: list[AIMessage]) -> None:
        if sum(len(m.content) for m in messages) > self.settings.ai_max_context_chars:
            raise ContextLimitExceededError()
