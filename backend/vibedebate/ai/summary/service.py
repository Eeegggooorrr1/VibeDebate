from dataclasses import dataclass
from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIUsage
from vibedebate.ai.retry.decorators import retry_ai_operation
from vibedebate.ai.retry.service import AIRetryService
from .config import SummarySettings
from .dto import ChatSummary
from .input import SummaryInputBuilder
from .output import SummaryOutputValidator
from .schema import summary_schema


@dataclass
class ContextSummarizer:
    generation: StructuredGenerationService
    prompts: PromptRenderer
    retry: AIRetryService
    settings: SummarySettings
    inputs: SummaryInputBuilder
    outputs: SummaryOutputValidator

    @retry_ai_operation
    async def summarize(
        self,
        context: dict,
        messages: list[dict],
        previous_summary: ChatSummary | None = None,
    ) -> tuple[ChatSummary, AIUsage]:
        source = self.inputs.build(context, messages, previous_summary)
        if not source.source_ids:
            raise ValueError("Cannot summarize an empty conversation")
        generated, usage = await self.generation.generate(
            summary_schema(len(source.source_ids)),
            self.prompts.render_task(
                "summary",
                max_chars=self.settings.compression_summary_chars
                - self.settings.compression_reference_reserve_chars,
            ),
            dict(
                context=source.context,
                previous_summary=source.previous_summary,
                messages=source.messages,
            ),
        )
        return self.outputs.restore(generated, source), usage
