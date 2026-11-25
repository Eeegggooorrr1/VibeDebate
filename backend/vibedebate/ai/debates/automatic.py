from dataclasses import dataclass
from typing import Any

from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService

from .dto import AutomaticDebateDraft, AutomaticDebateDrafts


@dataclass
class AutomaticDebateIntelligence:
    generation: StructuredGenerationService
    prompts: PromptRenderer
    retry: AIRetryService

    @retry_ai_operation
    async def propose(
        self, context: dict[str, Any], count: int
    ) -> list[AutomaticDebateDraft]:
        drafts, _ = await self.generation.generate(
            AutomaticDebateDrafts,
            self.prompts.render_task("automatic", count=count),
            context,
        )
        numbers = {draft.topic_number for draft in drafts.options}
        if (
            len(drafts.options) != count
            or len(numbers) != count
            or not numbers <= set(range(1, len(context["topics"]) + 1))
        ):
            raise AIInvalidResponseError("Invalid automatic debate selection")
        return drafts.options
