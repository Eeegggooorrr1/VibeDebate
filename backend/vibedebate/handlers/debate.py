from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Header, Query
from fastapi.responses import StreamingResponse
from dishka.integrations.fastapi import DishkaRoute, FromDishka
from vibedebate.core.auth.annotations import AuthenticatedUser
from vibedebate.schemas.requests.debate import (
    AdvancedDebateCreate,
    BasicDebateCreate,
    BasicDebatePreview,
    ChatCreate,
    MessageCreate,
    SuggestionRequest,
)
from vibedebate.schemas.responses.debate import (
    DebateDetail,
    BasicDebateSuggestions,
    DebateResponse,
    ChatResponse,
    MessageResponse,
)
from vibedebate.services.debate.service import DebateService
from vibedebate.ai.debates.dto import ChatSuggestion
from vibedebate.schemas.responses.debate import MessageAnalysisResponse

from vibedebate.ai.exercises.dto import (
    Exercise,
    ExerciseRequest,
    CheckRequest,
    Feedback,
)
from vibedebate.services.debate.exercises import ExerciseService
from vibedebate.services.debate.analysis_events import AnalysisEvents
from vibedebate.services.debate.automatic import AutomaticDebateService

router = APIRouter(prefix="/api/v1", route_class=DishkaRoute, tags=["debates"])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.post("/debates/basic/suggestions", response_model=BasicDebateSuggestions)
async def suggest_basic_debate(
    body: BasicDebatePreview,
    user: AuthenticatedUser,
    service: FromDishka[AutomaticDebateService],
) -> BasicDebateSuggestions:
    return await service.suggest(user, body)


@router.post("/debates/basic", response_model=DebateDetail, status_code=201)
async def create_basic_debate(
    body: BasicDebateCreate,
    user: AuthenticatedUser,
    service: FromDishka[AutomaticDebateService],
) -> DebateDetail:
    return await service.create(user, body)


@router.post("/debates/advanced", response_model=DebateDetail, status_code=201)
async def create_debate(
    body: AdvancedDebateCreate,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
) -> DebateDetail:
    return await service.create(user, body)


@router.get("/debates", response_model=list[DebateResponse])
async def list_debates(
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[DebateResponse]:
    return await service.list(user, limit, offset)


@router.get("/debates/{debate_id}", response_model=DebateDetail)
async def debate_detail(
    debate_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
) -> DebateDetail:
    return await service.detail(user, debate_id)


@router.get("/debates/{debate_id}/chats", response_model=list[ChatResponse])
async def list_chats(
    debate_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
) -> list[ChatResponse]:
    return (await service.detail(user, debate_id)).chats


@router.post("/debates/{debate_id}/chats", response_model=ChatResponse, status_code=201)
async def create_chat(
    debate_id: UUID,
    body: ChatCreate,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
) -> ChatResponse:
    return await service.create_chat(user, debate_id, body)


@router.get("/chats/{chat_id}", response_model=ChatResponse)
async def chat_detail(
    chat_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
) -> ChatResponse:
    return await service.chat(user, chat_id)


@router.get("/chats/{chat_id}/messages", response_model=list[MessageResponse])
async def list_messages(
    chat_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
    limit: Limit = 50,
    offset: Offset = 0,
    after_sequence: Annotated[int, Query(ge=0)] = 0,
) -> list[MessageResponse]:
    return await service.messages(user, chat_id, limit, offset, after_sequence)


@router.get("/chats/{chat_id}/analyses", response_model=list[MessageAnalysisResponse])
async def chat_analyses(
    chat_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
    message_ids: Annotated[list[UUID], Query(min_length=1, max_length=100)],
    fresh: bool = False,
):
    return await service.analyses_batch(
        user,
        chat_id,
        list(dict.fromkeys(message_ids)),
        fresh=fresh,
    )


@router.get("/chats/{chat_id}/analysis-events", response_class=StreamingResponse)
async def analysis_events(
    chat_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
    events: FromDishka[AnalysisEvents],
) -> StreamingResponse:
    await service.authorize_chat(user, chat_id)
    return StreamingResponse(
        events.stream(chat_id, user.expires_at),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/chats/{chat_id}/messages",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def send_message(
    chat_id: UUID,
    body: MessageCreate,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[!-~]+$"
        ),
    ],
) -> StreamingResponse:
    snapshot = await service.prepare_turn(user, chat_id, body, idempotency_key)

    return StreamingResponse(
        service.stream_turn(snapshot),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/debates/{debate_id}/chat-suggestions", response_model=ChatSuggestion)
async def suggest_chat(
    debate_id: UUID,
    body: SuggestionRequest,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
):
    return await service.suggest(user, debate_id, body)


@router.get("/messages/{message_id}/analysis", response_model=MessageAnalysisResponse)
async def message_analysis(
    message_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
):
    return await service.analysis(user, message_id)


@router.post(
    "/messages/{message_id}/analysis/retry", response_model=MessageAnalysisResponse
)
async def retry_analysis(
    message_id: UUID,
    user: AuthenticatedUser,
    service: FromDishka[DebateService],
):
    return await service.analysis(user, message_id, retry=True)


@router.post("/messages/{message_id}/exercises", response_model=Exercise)
async def exercise_generate(
    message_id: UUID,
    body: ExerciseRequest,
    user: AuthenticatedUser,
    service: FromDishka[ExerciseService],
):
    return await service.generate(user, message_id, body)


@router.post("/messages/{message_id}/exercises/check", response_model=Feedback)
async def exercise_check(
    message_id: UUID,
    body: CheckRequest,
    user: AuthenticatedUser,
    service: FromDishka[ExerciseService],
):
    return await service.check(user, message_id, body)


@router.delete("/debates/{debate_id}", status_code=200)
async def archive_debate(
    debate_id: UUID, user: AuthenticatedUser, service: FromDishka[DebateService]
):
    await service.archive_debate(user, debate_id)
    return {"archived": True}


@router.delete("/chats/{chat_id}", status_code=200)
async def archive_chat(
    chat_id: UUID, user: AuthenticatedUser, service: FromDishka[DebateService]
):
    await service.archive_chat(user, chat_id)
    return {"archived": True}
