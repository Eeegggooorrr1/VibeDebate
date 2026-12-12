from vibedebate.ai.summary.dto import SummaryState
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID
from vibedebate.schemas.responses.debate import MessageResponse
from vibedebate.ai.providers.dto import AIMessage, AIStreamOptions
from vibedebate.schemas.internal.analysis import AnalysisContext


@dataclass
class PreparedTurn:
    user: MessageResponse
    response: MessageResponse
    replay: bool
    messages: list[AIMessage] = field(default_factory=list)
    summary_state: SummaryState | None = None
    history: list[MessageResponse] = field(default_factory=list)
    first_attack: bool = False
    context: dict[str, Any] = field(default_factory=dict)
    user_id: UUID | None = None
    debate_id: UUID | None = None
    analysis_context: AnalysisContext | None = None
    stream_options: AIStreamOptions | None = None
