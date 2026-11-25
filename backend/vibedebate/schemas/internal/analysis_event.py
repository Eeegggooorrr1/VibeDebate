from typing import Literal
from uuid import UUID

from pydantic import BaseModel

ANALYSIS_EVENT_CHANNEL = "vibedebate_analysis"


class AnalysisEvent(BaseModel):
    chat_id: UUID
    message_id: UUID
    status: Literal["completed", "failed"]
