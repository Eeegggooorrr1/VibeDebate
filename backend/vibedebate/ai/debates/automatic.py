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
    async def generate_basic_debate_options(
        self, context: dict[str, Any], count: int
    ) -> list[AutomaticDebateDraft]:
        drafts, _ = await self.generation.generate(
            AutomaticDebateDrafts,
            self.prompts.render_task("automatic", count=count),
            context,
        )
        topics = {topic["topic_number"]: topic for topic in context["topics"]}
        numbers = {draft.topic_number for draft in drafts.options}
        if (
            len(drafts.options) != count
            or len(numbers) != count
            or not numbers <= topics.keys()
        ):
            raise AIInvalidResponseError("Invalid automatic debate selection")
        chosen = [topics[number] for number in numbers]
        if len({topic["category"] for topic in chosen}) < context["minimum_categories"]:
            raise AIInvalidResponseError(
                "Automatic selection needs more distinct categories"
            )
        if any(topic["preferred"] for topic in topics.values()) and not any(
            topic["preferred"] for topic in chosen
        ):
            raise AIInvalidResponseError(
                "Automatic selection is missing a preferred topic"
            )
        return drafts.options
