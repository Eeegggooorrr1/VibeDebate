from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID


from vibedebate.ai.debates.dto import ChatSuggestion
from vibedebate.schemas.internal.debate import PreparedTurn
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.requests.debate import (
    AdvancedDebateCreate,
    BasicDebateCreate,
    BasicDebatePreview,
    ChatCreate,
    MessageCreate,
    SuggestionRequest,
)
from vibedebate.schemas.responses.debate import (
    BasicDebateSuggestions,
    MessageAnalysisResponse,
    DebateResponse,
    DebateDetail,
    ChatResponse,
    MessageResponse,
)

from vibedebate.services.debate.creation import DebateCreationService
from vibedebate.services.debate.queries import DebateQueryService
from vibedebate.services.debate.archiving import DebateArchiveService
from vibedebate.services.debate.turns import DebateTurnService
from vibedebate.services.debate.automatic import AutomaticDebateService
from vibedebate.services.debate.exercises import ExerciseService
from vibedebate.services.debate.analysis_events import AnalysisEvents
from vibedebate.ai.exercises.dto import (
    Exercise,
    ExerciseRequest,
    CheckRequest,
    Feedback,
)


@dataclass
class DebateService:
    creation: DebateCreationService
    queries: DebateQueryService
    archives: DebateArchiveService
    turns: DebateTurnService
    automatic: AutomaticDebateService
    exercises: ExerciseService
    events: AnalysisEvents

    async def create_advanced_debate(
        self,
        current: CurrentUser,
        request: AdvancedDebateCreate,
    ) -> DebateDetail:
        return await self.creation.create_advanced_debate(current, request)

    async def create_chat(
        self,
        current: CurrentUser,
        debate_id: UUID,
        request: ChatCreate,
    ) -> ChatResponse:
        return await self.creation.create_chat(current, debate_id, request)

    async def suggest_chat_subtopic(
        self,
        current: CurrentUser,
        debate_id: UUID,
        request: SuggestionRequest,
    ) -> ChatSuggestion:
        return await self.creation.suggest_chat_subtopic(current, debate_id, request)

    async def list_debates(
        self,
        current: CurrentUser,
        limit: int,
        offset: int,
    ) -> list[DebateResponse]:
        return await self.queries.list_debates(current, limit, offset)

    async def get_debate_detail(
        self,
        current: CurrentUser,
        debate_id: UUID,
    ) -> DebateDetail:
        return await self.queries.get_debate_detail(current, debate_id)

    async def get_message_analysis(
        self,
        current: CurrentUser,
        message_id: UUID,
        *,
        retry: bool = False,
    ) -> dict:
        return await self.queries.get_message_analysis(current, message_id, retry=retry)

    async def get_chat(
        self,
        current: CurrentUser,
        chat_id: UUID,
    ) -> ChatResponse:
        return await self.queries.get_chat(current, chat_id)

    async def list_chat_messages(
        self,
        current: CurrentUser,
        chat_id: UUID,
        limit: int,
        offset: int,
        after_sequence: int = 0,
    ) -> list[MessageResponse]:
        return await self.queries.list_chat_messages(
            current, chat_id, limit, offset, after_sequence
        )

    async def list_chat_analyses(
        self,
        current: CurrentUser,
        chat_id: UUID,
        message_ids: list[UUID],
        *,
        fresh: bool = False,
    ) -> list[MessageAnalysisResponse]:
        return await self.queries.list_chat_analyses(
            current, chat_id, message_ids, fresh=fresh
        )

    async def archive_debate(
        self,
        current: CurrentUser,
        debate_id: UUID,
    ) -> None:
        return await self.archives.archive_debate(current, debate_id)

    async def archive_chat(
        self,
        current: CurrentUser,
        chat_id: UUID,
    ) -> None:
        return await self.archives.archive_chat(current, chat_id)

    async def reserve_and_prepare_turn(
        self,
        current: CurrentUser,
        chat_id: UUID,
        request: MessageCreate,
        key: str,
    ) -> PreparedTurn:
        return await self.turns.reserve_and_prepare_turn(current, chat_id, request, key)

    def stream_opponent_reply(
        self,
        snapshot: PreparedTurn,
    ) -> AsyncIterator[str]:
        return self.turns.stream_opponent_reply(snapshot)

    async def suggest_basic_debate_options(
        self,
        current: CurrentUser,
        request: BasicDebatePreview,
    ) -> BasicDebateSuggestions:
        return await self.automatic.suggest_basic_debate_options(current, request)

    async def create_basic_debate(
        self,
        current: CurrentUser,
        request: BasicDebateCreate,
    ) -> DebateDetail:
        return await self.automatic.create_basic_debate(current, request)

    async def generate_analysis_exercise(
        self,
        current: CurrentUser,
        message_id: UUID,
        request: ExerciseRequest,
    ) -> Exercise:
        return await self.exercises.generate_analysis_exercise(
            current, message_id, request
        )

    async def check_exercise_answer(
        self,
        current: CurrentUser,
        message_id: UUID,
        request: CheckRequest,
    ) -> Feedback:
        return await self.exercises.check_exercise_answer(current, message_id, request)

    async def open_analysis_event_stream(
        self,
        current: CurrentUser,
        chat_id: UUID,
    ) -> AsyncIterator[str]:
        await self.queries.authorize_chat(current, chat_id)

        return self.events.stream_chat_analysis_events(chat_id, current.expires_at)
