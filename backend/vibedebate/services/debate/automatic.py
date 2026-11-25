from dataclasses import dataclass
from random import SystemRandom

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.debates.automatic import AutomaticDebateIntelligence
from vibedebate.ai.providers.exceptions import (
    AINotConfiguredError,
    AIInvalidResponseError,
    AITransientError,
)
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.core.config.automatic import AutomaticDebateSettings
from vibedebate.core.db import transaction
from vibedebate.core.exceptions import ServiceUnavailableError
from vibedebate.repositories.automatic import AutomaticDebateRepository
from vibedebate.repositories.debate import DebateRepository
from vibedebate.repositories.usage import UsageRepository
from vibedebate.repositories.user_questionnaire import UserQuestionnaireRepository
from vibedebate.schemas.internal.automatic import AutomaticTopic
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.requests.debate import BasicDebateCreate, BasicDebatePreview
from vibedebate.schemas.responses.debate import (
    BasicDebateOption,
    BasicDebateSuggestions,
    DebateDetail,
)
from vibedebate.services.debate.automatic_policy import (
    AutomaticDifficultyPolicy,
    AutomaticTopicPolicy,
)
from vibedebate.services.debate.service import DebateService


class BasicCatalogUnavailableError(ServiceUnavailableError):
    code = "basic_catalog_unavailable"
    message = "At least three available catalog topics are required"


@dataclass
class AutomaticDebateService:
    debate: DebateService
    factory: async_sessionmaker[AsyncSession]
    settings: AutomaticDebateSettings
    topic_policy: AutomaticTopicPolicy
    difficulty_policy: AutomaticDifficultyPolicy
    intelligence: AutomaticDebateIntelligence
    usage: AIUsageContext

    async def suggest(
        self, current: CurrentUser, request: BasicDebatePreview
    ) -> BasicDebateSuggestions:
        random = SystemRandom()
        async with transaction(self.factory) as session:
            user_id = await self.debate._user(session, current)
            repository = AutomaticDebateRepository(session)
            profile = await UserQuestionnaireRepository(session).read(user_id)
            samples = await repository.practice(user_id, self.settings.recent_debates)
            levels = await DebateRepository(session).basic_difficulties()
            difficulty = self.difficulty_policy.choose(levels, profile, samples)
            pool = self.topic_policy.eligible(
                await repository.topics(),
                set(request.excluded_topic_ids),
                await repository.recent_topics(user_id, self.settings.recent_topics),
            )
            if len(pool) < self.settings.offer_count:
                raise BasicCatalogUnavailableError()
            personalized = bool(
                profile.interests
                or profile.goals
                or profile.level
                or profile.preferred_difficulty
                or samples
            )
            if personalized:
                await self.debate.quota.require(UsageRepository(session), user_id)

        if not personalized:
            return self._catalog_suggestions(pool, difficulty, random)

        candidates = self.topic_policy.shortlist(
            pool, set(profile.interests), samples, random
        )
        context = {
            "goals": profile.goals,
            "difficulty": difficulty,
            "topics": [
                {
                    "topic_number": number,
                    "category": topic.category,
                    "title": topic.title,
                    "description": topic.description,
                    "positions": topic.positions,
                }
                for number, topic in enumerate(candidates, start=1)
            ],
        }
        try:
            with self.usage.scope(user_id, "basic_suggestions"):
                drafts = await self.intelligence.propose(
                    context, self.settings.offer_count
                )
        except (AINotConfiguredError, AIInvalidResponseError, AITransientError):
            return self._catalog_suggestions(candidates, difficulty, random)

        return BasicDebateSuggestions(
            difficulty=difficulty,
            options=[
                self._option(
                    candidates[draft.topic_number - 1],
                    draft.user_position,
                    draft.opponent_position,
                )
                for draft in drafts
            ],
        )

    async def create(
        self, current: CurrentUser, request: BasicDebateCreate
    ) -> DebateDetail:
        async with transaction(self.factory) as session:
            user_id = await self.debate._user(session, current)
            profile = await UserQuestionnaireRepository(session).read(user_id)
            samples = await AutomaticDebateRepository(session).practice(
                user_id, self.settings.recent_debates
            )
            levels = await DebateRepository(session).basic_difficulties()
        return await self.debate.create_basic(
            current, request, self.difficulty_policy.choose(levels, profile, samples)
        )

    def _catalog_suggestions(
        self, topics: list[AutomaticTopic], difficulty: int, random: SystemRandom
    ) -> BasicDebateSuggestions:
        return BasicDebateSuggestions(
            difficulty=difficulty,
            options=[
                self._option(topic, *random.sample(topic.positions, 2))
                for topic in random.sample(topics, self.settings.offer_count)
            ],
        )

    @staticmethod
    def _option(
        topic: AutomaticTopic, user_position: str, opponent_position: str
    ) -> BasicDebateOption:
        return BasicDebateOption(
            topic_id=topic.id,
            category=topic.category,
            topic_title=topic.title,
            user_position=user_position,
            opponent_position=opponent_position,
        )
