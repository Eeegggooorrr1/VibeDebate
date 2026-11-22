from typing import NamedTuple
from uuid import UUID

from vibedebate.ai.providers.dto import AIMessage


class AnalysisContext(NamedTuple):
    messages: list[AIMessage]
    user_id: UUID
    debate_id: UUID
    chat_id: UUID
