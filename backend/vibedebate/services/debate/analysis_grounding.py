from dataclasses import dataclass
from uuid import UUID

from vibedebate.ai.analysis.evidence import (
    AnalysisEvidencePolicy,
    AnalysisEvidenceRenderer,
)
from vibedebate.ai.providers.dto import AIMessage
from vibedebate.ai.summary.dto import SummaryState
from vibedebate.repositories.debates.analysis_evidence import AnalysisEvidenceRepository


@dataclass
class AnalysisGroundingService:
    repository: AnalysisEvidenceRepository
    policy: AnalysisEvidencePolicy
    renderer: AnalysisEvidenceRenderer

    async def attach_analysis_evidence(
        self,
        messages: list[AIMessage],
        chat_id: UUID,
        state: SummaryState | None,
        answer: str,
    ) -> list[AIMessage]:
        if state is None:
            return messages
        candidates = await self.repository.candidates(
            chat_id,
            state.covered_through_sequence_no,
            self.policy.source_ids(state, answer),
            self.policy.settings.evidence_initial_messages,
        )
        return self.renderer.attach(messages, candidates)
