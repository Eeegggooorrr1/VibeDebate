import re
from dataclasses import dataclass
from uuid import UUID

from vibedebate.ai.generation.budget import ContextBudgetPolicy
from vibedebate.ai.generation.exceptions import ContextLimitExceededError
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIMessage
from vibedebate.ai.summary.dto import SummaryState

from .config import AnalysisSettings
from .dto import AnalysisResult


@dataclass
class AnalysisEvidencePolicy:
    settings: AnalysisSettings

    def source_ids(self, state: SummaryState, answer: str) -> list[UUID]:
        words = set(re.findall(r"[^\W_]{4,}", answer.casefold()))
        points = sorted(
            state.summary.points,
            key=lambda point: -len(
                words & set(re.findall(r"[^\W_]{4,}", point.claim.casefold()))
            ),
        )
        return list(
            dict.fromkeys(
                UUID(source) for point in points for source in point.source_message_ids
            )
        )


@dataclass
class AnalysisEvidenceRenderer:
    settings: AnalysisSettings
    prompts: PromptRenderer
    budget: ContextBudgetPolicy

    def attach(self, messages: list[AIMessage], candidates) -> list[AIMessage]:
        selected = []
        result = messages
        insertion = next(
            (
                index
                for index, message in enumerate(messages)
                if message.role != "system"
            ),
            len(messages) - 1,
        )
        task = self.prompts.render_task("analysis")
        schema = AnalysisResult.model_json_schema()
        for message in candidates:
            if len(selected) >= self.settings.evidence_max_messages:
                break
            trial = selected + [
                dict(
                    message_id=str(message.id),
                    role=message.role,
                    sequence_no=message.sequence_no,
                    content=message.content,
                )
            ]
            block = self.prompts.render_template(
                self.settings.evidence_template, messages=trial
            )
            if len(block) > self.settings.evidence_max_chars:
                continue
            enriched = (
                messages[:insertion]
                + [AIMessage(role="system", content=block)]
                + messages[insertion:]
            )
            try:
                self.budget.ensure_prompt_fits_context(
                    self.prompts.structured_messages(
                        task,
                        schema,
                        {"messages": [message.model_dump() for message in enriched]},
                    )
                )
            except ContextLimitExceededError:
                continue
            selected = trial
            result = enriched
        return result
