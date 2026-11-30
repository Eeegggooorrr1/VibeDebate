from dataclasses import dataclass

from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIGenerationOptions
from vibedebate.ai.providers.dto import AIMessage, AIUsage
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService

from .config import AnalysisSettings
from .dto import AnalysisResult
from .interfaces import MessageAnalyzer


@dataclass
class TemplateMessageAnalyzer(MessageAnalyzer):
    generation: StructuredGenerationService
    prompts: PromptRenderer
    retry: AIRetryService
    settings: AnalysisSettings

    async def evaluate_message(
        self,
        messages: list[AIMessage],
    ) -> AnalysisResult:
        result, _ = await self.analyze_with_usage(messages)

        return result

    @retry_ai_operation
    async def analyze_with_usage(
        self,
        messages: list[AIMessage],
    ) -> tuple[AnalysisResult, AIUsage]:
        if not messages or messages[-1].role != "user":
            raise ValueError("Analysis must end with the evaluated user message")

        result, usage = await self.generation.generate(
            AnalysisResult,
            self.prompts.render_task("analysis"),
            {"messages": [m.model_dump() for m in messages]},
            options=AIGenerationOptions(temperature=self.settings.temperature),
        )

        keys = [d.key for d in result.dimensions]

        if len(keys) != len(self.settings.weights) or set(keys) != set(
            self.settings.weights
        ):
            raise AIInvalidResponseError("Invalid analysis dimensions")

        if any(
            not i.evidence_quote.strip() or i.evidence_quote not in messages[-1].content
            for i in result.issues
        ):
            raise AIInvalidResponseError("Analysis evidence does not match the message")

        applicable = [d for d in result.dimensions if d.applicable]
        result.overall_score = (
            round(
                100
                * sum(d.score / 4 * self.settings.weights[d.key] for d in applicable)
                / sum(self.settings.weights[d.key] for d in applicable),
                2,
            )
            if applicable and result.is_substantive
            else None
        )

        return result, usage
