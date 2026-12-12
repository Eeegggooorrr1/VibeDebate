from dataclasses import dataclass
from typing import Any

from vibedebate.ai.content_policy.checks import ContentCheckService
from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIGenerationOptions, AIUsage
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService

from .config import DebateAISettings
from .dto import (
    ChatSeed,
    ChatSuggestion,
    ChatSuggestionResult,
    DebatePlan,
    DebatePlanResult,
    DebateSetupRefusal,
    DefenseSeedResult,
    SubtopicRefusal,
    SubtopicReview,
)
from .exceptions import DebateSetupRejectedError, SubtopicRejectedError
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

    async def check_subtopic(self, context: dict[str, Any]) -> None:
        review = await self._review_subtopic(context)
        if refusal := review.input_refusal or review.candidate_refusal:
            raise SubtopicRejectedError(refusal)

    async def _review_subtopic(self, context: dict[str, Any]) -> SubtopicReview:
        review, _ = await self.generation.generate(
            SubtopicReview,
            self.prompts.render_template("tasks/subtopic_review/main.jinja"),
            self._assigned_context(context),
            options=AIGenerationOptions(
                temperature=self.settings.subtopic_review_temperature,
            ),
        )
        return review

    @staticmethod
    def _assigned_context(context: dict[str, Any]) -> dict[str, Any]:
        assigned, other = (
            ("user_position", "opponent_position")
            if context["side"] == "attack"
            else ("opponent_position", "user_position")
        )
        return {
            **{
                key: value
                for key, value in context.items()
                if key not in (assigned, other)
            },
            "assigned_position": context.get(assigned, ""),
            "other_position": context.get(other, ""),
        }

    async def _check_generated_subtopic(
        self, context: dict[str, Any], candidate: ChatSeed
    ) -> None:
        review = await self._review_subtopic(
            {
                **{
                    key: context[key]
                    for key in ("topic", "user_position", "opponent_position", "side")
                    if key in context
                },
                "title": context.get("direction", context.get("title", "")),
                "description": context.get("description", ""),
                "candidate": candidate.model_dump(),
            }
        )
        if review.input_refusal:
            raise SubtopicRejectedError(review.input_refusal)
        if review.candidate_refusal:
            raise AIInvalidResponseError("Generated subtopic violates the debate scope")

    @retry_ai_operation
    async def generate_debate_plan(
        self,
        context: dict[str, Any],
    ) -> tuple[DebatePlan, AIUsage]:
        result, usage = await self.generation.generate(
            DebatePlanResult,
            self.prompts.plan_task(self.settings.defense_chat_count, context),
            context,
        )

        plan = result.root
        if isinstance(plan, DebateSetupRefusal):
            raise DebateSetupRejectedError(plan.refusal)

        if len(plan.chats) != self.settings.defense_chat_count:
            raise AIInvalidResponseError("Incorrect number of defense chats")

        return plan, usage

    @retry_ai_operation
    async def generate_chat_seed(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSeed, AIUsage]:
        if context["side"] == "attack":
            attack = {
                k: v for k, v in context.items() if k not in ("persona", "difficulty")
            }
            return await self.generation.generate(
                ChatSeed, self.prompts.render_task("attack", context=attack), attack
            )

        defense = {k: v for k, v in context.items() if k != "existing_topics"}
        result, usage = await self.generation.generate(
            DefenseSeedResult,
            self.prompts.render_task("defense", context=defense),
            self._assigned_context(defense),
        )
        if isinstance(result.root, SubtopicRefusal):
            raise SubtopicRejectedError(result.root.refusal)
        await self._check_generated_subtopic(defense, result.root)
        return result.root, usage

    @retry_ai_operation
    async def generate_chat_subtopic(
        self,
        context: dict[str, Any],
    ) -> tuple[ChatSuggestion, AIUsage]:
        if context["side"] == "attack":
            context = {
                k: v
                for k, v in context.items()
                if k not in ("persona", "difficulty")
            }

        outcome, usage = await self.generation.generate(
            ChatSuggestionResult,
            self.prompts.render_task("suggest", context=context),
            self._assigned_context(context),
        )
        result = outcome.root
        if isinstance(result, SubtopicRefusal):
            raise SubtopicRejectedError(result.refusal)

        if context["side"] == "attack" and not result.hint:
            raise AIInvalidResponseError("Attack suggestion requires a hint")

        if context["side"] == "defense":
            result.hint = None

        await self._check_generated_subtopic(context, result)
        return result, usage
