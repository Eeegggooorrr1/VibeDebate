from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from vibedebate.ai.content_policy.exceptions import AIContentBlockedError
from vibedebate.ai.content_policy.service import ContentPolicyService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIGenerationOptions
from vibedebate.ai.providers.dto import AIUsage
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.providers.interfaces import AIProvider
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService

from .budget import ContextBudgetPolicy
from .dto import StructuredResult


@dataclass
class StructuredGenerationService:
    provider: AIProvider
    prompts: PromptRenderer
    budget: ContextBudgetPolicy
    content_policy: ContentPolicyService
    retry: AIRetryService

    @retry_ai_operation
    async def generate(
        self,
        schema: type[StructuredResult],
        task: str,
        context: dict[str, Any],
        *,
        options: AIGenerationOptions | None = None,
    ) -> tuple[StructuredResult, AIUsage]:
        messages = self.prompts.structured_messages(
            task, schema.model_json_schema(), context
        )
        self.budget.ensure_prompt_fits_context(messages)
        result = await self.provider.complete(
            messages, json_output=True, options=options
        )

        if self.content_policy.refusal(result.content):
            raise AIContentBlockedError(usage=result.usage)

        try:
            return schema.model_validate_json(result.content), result.usage
        except ValidationError as exc:
            raise AIInvalidResponseError("Invalid structured AI response") from exc
