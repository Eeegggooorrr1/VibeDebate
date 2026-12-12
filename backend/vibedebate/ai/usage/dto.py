from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class UsageScope(BaseModel):
    user_id: UUID
    operation_type: str
    debate_id: UUID | None = None
    chat_id: UUID | None = None
    message_id: UUID | None = None


class UsageEvent(UsageScope):
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    reasoning_tokens: int
    usage_reported: bool
    estimated_cost: Decimal | None = None
    currency: str
    is_estimated: bool
    latency_ms: int
    status: str
