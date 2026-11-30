from dataclasses import dataclass
from random import SystemRandom

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from typing import Any
from uuid import UUID

from vibedebate.ai.exercises.dto import (
    CheckRequest,
    Exercise,
    ExerciseRequest,
    Feedback,
)
from vibedebate.ai.exercises.policy import ExercisePolicy
from vibedebate.ai.exercises.service import ExerciseGenerator
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.repositories.debates.repository import DebateRepository
from vibedebate.repositories.usage.quota import UsageRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.services.debate.exceptions import (
    ExerciseCheckedLocallyError,
    ExerciseIssueUnavailableError,
    ExerciseKindMismatchError,
)
from vibedebate.services.debate.queries import DebateQueryService
from vibedebate.services.usage import UsageQuota


@dataclass
class ExerciseService:
    queries: DebateQueryService
    factory: async_sessionmaker[AsyncSession]
    quota: UsageQuota
    generator: ExerciseGenerator
    policy: ExercisePolicy
    usage: AIUsageContext

    async def _load_exercise_context(
        self, current: CurrentUser, message_id: UUID, index: int
    ) -> tuple[dict[str, Any], dict[str, UUID]]:
        analysis = await self.queries.get_message_analysis(current, message_id)

        if analysis["status"] != "completed" or index >= len(analysis["issues"]):
            raise ExerciseIssueUnavailableError()

        async with self.factory() as session:
            repo = DebateRepository(session)
            message = await repo.get_message(message_id)
            chat = await repo.get_chat_for_message(message_id)
            await self.quota.require(UsageRepository(session), chat.user_id)
            previous = await repo.previous_assistant_message(
                chat.id, message.sequence_no
            )

            context = dict(
                issue=analysis["issues"][index],
                answer=message.content,
                previous=(
                    message.reply_to_content
                    if message.reply_to_message_id
                    else (previous.content if previous else "")
                ),
                topic=chat.title,
            )
            scope = dict(
                user_id=chat.user_id,
                debate_id=chat.debate_id,
                chat_id=chat.id,
                message_id=message_id,
            )

        return context, scope

    async def generate_analysis_exercise(
        self, current: CurrentUser, message_id: UUID, request: ExerciseRequest
    ) -> Exercise:
        context, scope = await self._load_exercise_context(
            current, message_id, request.issue_index
        )

        kind = SystemRandom().choice(self.policy.kinds(context["issue"]["type"]))

        with self.usage.scope(**scope, operation_type="exercise_generate"):
            result, _ = await self.generator.generate(kind, context)

        if kind not in ("quiz", "order"):
            result = Exercise(**result.model_dump(), items=[], solution=[])

        if result.kind != kind:
            raise ExerciseKindMismatchError()

        if result.kind in ("quiz", "order"):
            permutation = list(range(len(result.items)))
            SystemRandom().shuffle(permutation)

            if permutation == result.solution:
                permutation.reverse()

            result.items = [result.items[i] for i in permutation]
            result.solution = [permutation.index(i) for i in result.solution]

        return result

    async def check_exercise_answer(
        self, current: CurrentUser, message_id: UUID, request: CheckRequest
    ) -> Feedback:
        if request.exercise.kind in ("quiz", "order"):
            raise ExerciseCheckedLocallyError()

        context, scope = await self._load_exercise_context(
            current, message_id, request.issue_index
        )

        with self.usage.scope(**scope, operation_type="exercise_feedback"):
            result, _ = await self.generator.feedback(
                dict(context=context, **request.model_dump()),
            )

        if (
            request.exercise.kind != "coach"
            or len(request.history) == 2
            or result.achieved
        ):
            result.next_question = ""

        return result
