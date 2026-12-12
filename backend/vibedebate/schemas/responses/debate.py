from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from vibedebate.ai.analysis.dto import AnalysisDimension, AnalysisIssue
from vibedebate.ai.providers.dto import AISource


class ORMResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ChatResponse(ORMResponse):
    id: UUID
    debate_id: UUID
    side: str
    title: str
    description: str
    seed_claim: str
    attack_hint: str | None = None
    scored_answers: int
    score_total: float
    good_streak: int
    progress: int
    mastery_source: str | None = None
    mastered_at: datetime | None
    opponent_persona_id: UUID
    difficulty: int
    status: str
    created_at: datetime


class DebateResponse(ORMResponse):
    id: UUID
    mode: str
    topic_id: UUID | None
    custom_topic: str | None
    topic_title: str
    user_position: str
    opponent_position: str
    status: str
    created_at: datetime


class DebateDetail(DebateResponse):
    chats: list[ChatResponse]


class BasicDebateOption(BaseModel):
    topic_id: UUID
    category: str
    topic_title: str
    user_position: str
    opponent_position: str


class BasicDebateSuggestions(BaseModel):
    difficulty: int
    options: list[BasicDebateOption]


class MessageResponse(ORMResponse):
    reply_to_message_id: UUID | None = None
    reply_to_content: str | None = None
    id: UUID
    chat_id: UUID
    sequence_no: int
    role: str
    content: str
    sources: list[AISource] = Field(default_factory=list)
    generation_status: str
    client_request_id: str | None
    created_at: datetime


class MessageAnalysisResponse(BaseModel):
    message_id: UUID
    status: Literal["pending", "running", "completed", "failed"]
    is_substantive: bool | None
    overall_score: float | None
    confidence: float | None
    dimensions: list[AnalysisDimension]
    strengths: list[str]
    conduct_flags: list[str]
    issues: list[AnalysisIssue]
    next_step: str | None
