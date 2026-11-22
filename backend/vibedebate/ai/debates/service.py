from dataclasses import dataclass
from typing import Any

from vibedebate.ai.content_policy.checks import ContentCheckService
from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIUsage
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService

from .config import DebateAISettings
from .dto import DebatePlan, ChatSeed, ChatSuggestion
from .interfaces import DebateIntelligence


@dataclass
class TemplateDebateIntelligence(DebateIntelligence):
    generation: StructuredGenerationService
    settings: DebateAISettings
    prompts: PromptRenderer
    retry: AIRetryService
    content_checks: ContentCheckService

    async def check_content(self, context: dict[str, Any]) -> None:
        await self.content_checks.check(context)

    @retry_ai_operation
    async def plan(
        self,
        context: dict[str, Any],
    ) -> tuple[DebatePlan, AIUsage]:
        plan, usage = await self.generation.generate(
            DebatePlan,
            self.prompts.plan_task(self.settings.defense_chat_count, context),
            context,
        )

        if len(plan.chats) != self.settings.defense_chat_count:
            raise AIInvalidResponseError("Incorrect number of defense chats")

        return plan, usage

    @retry_ai_operation
    async def seed(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSeed, AIUsage]:
        if context.get("side") == "attack":
            context = {
                k: v for k, v in context.items() if k not in ("persona", "difficulty")
            }
        if context.get("side") == "defense":
            context = {
                "side": "defense",
                "topic": context.get("topic", ""),
                "ai_thesis": "\n".join(
                    filter(None, (context.get("title"), context.get("description")))
                ),
                "persona": context.get("persona", {}),
                "difficulty": context.get("difficulty", 1),
            }

        return await self.generation.generate(
            ChatSeed,
            self.prompts.render_task(
                "attack" if context.get("side") == "attack" else "defense",
                context=context,
            ),
            context,
        )

    @retry_ai_operation
    async def suggest(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSuggestion, AIUsage]:
        if context["side"] == "attack":
            context = {
                k: v
                for k, v in context.items()
                if k not in ("opponent_position", "persona", "difficulty")
            }

        result, usage = await self.generation.generate(
            ChatSuggestion,
            self.prompts.render_task("suggest", context=context),
            context,
        )

        if context["side"] == "attack" and not result.hint:
            raise AIInvalidResponseError("Attack suggestion requires a hint")

        if context["side"] == "defense":
            result.hint = None

        return result, usage
