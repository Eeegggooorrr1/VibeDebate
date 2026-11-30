from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from vibedebate.core.config.automatic import AutomaticDebateSettings
from vibedebate.core.config.skills import SkillsSettings
from vibedebate.models.enums import UserStatus
from vibedebate.repositories.debates.automatic import AutomaticDebateRepository
from vibedebate.repositories.catalog.repository import CategoryRepository
from vibedebate.repositories.accounts.skills import SkillsRepository
from vibedebate.repositories.accounts.user import UserRepository
from vibedebate.repositories.accounts.questionnaire import UserQuestionnaireRepository
from vibedebate.schemas.internal.user import CurrentUser
from vibedebate.schemas.responses.skills import SkillDimension, SkillsReport, TopicSkill
from vibedebate.services.debate.automatic_policy import PracticePolicy
from vibedebate.services.user.exceptions import UserDeletedError


@dataclass
class UserSkillsService:
    session: AsyncSession
    automatic: AutomaticDebateRepository
    repository: SkillsRepository
    policy: PracticePolicy
    automatic_settings: AutomaticDebateSettings
    settings: SkillsSettings

    async def report(self, current: CurrentUser) -> SkillsReport:
        user = await UserRepository(self.session).get_or_create_user(
            current.subject, current.display_name
        )
        if user.status == UserStatus.DELETED:
            raise UserDeletedError()

        profile = await UserQuestionnaireRepository(self.session).read(user.id)
        samples = defaultdict(list)
        for sample in await self.automatic.list_recent_practice_samples(
            user.id, self.automatic_settings.recent_debates
        ):
            samples[sample.category_id].append(sample)
        topic_counts = Counter(
            topic.category_id for topic in await self.automatic.list_basic_debate_topics()
        )

        categories = []
        for category in await CategoryRepository(self.session).list_active_categories():
            practice = samples[category.id]
            score = self.policy.reliable_score(practice)
            state = "insufficient"
            if score is not None:
                state = (
                    "strong"
                    if score >= self.automatic_settings.strong_score
                    else "practice"
                )
            categories.append(
                TopicSkill(
                    category_id=category.id,
                    name=category.name,
                    state=state,
                    interested=category.id in profile.interests,
                    answers=sum(item.answers for item in practice),
                    debates=len({item.debate_id for item in practice}),
                    can_train=topic_counts[category.id]
                    >= self.automatic_settings.offer_count,
                )
            )

        period = timedelta(days=self.settings.period_days)
        now = datetime.now(timezone.utc)
        results = await self.repository.dimensions(
            user.id,
            self.automatic_settings.recent_debates,
            self.settings.dimensions,
            now - 2 * period,
            now - period,
        )
        dimensions = []
        for key in self.settings.dimensions:
            current_samples = results.get((key, True), [])
            score = self.policy.reliable_score(current_samples)
            previous = self.policy.reliable_score(results.get((key, False), []))
            dimensions.append(
                SkillDimension(
                    key=key,
                    score=self._percent(score) if score is not None else None,
                    change=(
                        self._percent(score) - self._percent(previous)
                        if score is not None and previous is not None
                        else None
                    ),
                    answers=sum(sample.answers for sample in current_samples),
                )
            )
        return SkillsReport(
            period_days=self.settings.period_days,
            dimensions=dimensions,
            categories=categories,
        )

    def _percent(self, score: float) -> int:
        return round(100 * score / self.settings.rubric_max_score)
