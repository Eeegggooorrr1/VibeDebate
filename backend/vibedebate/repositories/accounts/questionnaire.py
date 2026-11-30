from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.models.user import UserInterest, UserQuestionnaire
from vibedebate.schemas.internal.user import QuestionnaireSnapshot
from vibedebate.schemas.requests.user import ProfileUpdate


@dataclass
class UserQuestionnaireRepository:
    session: AsyncSession

    async def read(self, user_id: UUID) -> QuestionnaireSnapshot:
        interests = (
            select(func.array_agg(UserInterest.topic_category_id))
            .where(UserInterest.user_id == UserQuestionnaire.user_id)
            .scalar_subquery()
        )
        row = (
            await self.session.execute(
                select(UserQuestionnaire, interests).where(
                    UserQuestionnaire.user_id == user_id
                )
            )
        ).one_or_none()
        if row is None:
            return QuestionnaireSnapshot()

        questionnaire, category_ids = row
        return QuestionnaireSnapshot(
            level=questionnaire.level,
            goals=questionnaire.goals,
            preferred_difficulty=questionnaire.preferred_difficulty,
            onboarding_completed=questionnaire.onboarding_completed,
            interests=category_ids or [],
        )

    async def save(self, user_id: UUID, profile: ProfileUpdate) -> None:
        answers = {
            "level": profile.level,
            "goals": profile.goals,
            "preferred_difficulty": profile.preferred_difficulty,
            "onboarding_completed": True,
        }
        await self.session.execute(
            insert(UserQuestionnaire)
            .values(user_id=user_id, **answers)
            .on_conflict_do_update(
                index_elements=[UserQuestionnaire.user_id], set_=answers
            )
        )
        await self.session.execute(
            delete(UserInterest).where(UserInterest.user_id == user_id)
        )
        self.session.add_all(
            UserInterest(user_id=user_id, topic_category_id=category_id)
            for category_id in profile.interests
        )
        await self.session.flush()
