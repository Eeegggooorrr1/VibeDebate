from collections.abc import AsyncIterator

from dishka import Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.analysis.evidence import (
    AnalysisEvidencePolicy,
    AnalysisEvidenceRenderer,
)
from vibedebate.ai.analysis.interfaces import MessageAnalyzer
from vibedebate.ai.debates.automatic import AutomaticDebateIntelligence
from vibedebate.ai.prompts.references import ReplyReferenceRenderer
from vibedebate.ai.summary.builder import ChatContextBuilder
from vibedebate.ai.summary.policy import ContextCompressionPolicy
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.core.config.analysis_worker import AnalysisWorkerSettings
from vibedebate.core.config.automatic import AutomaticDebateSettings
from vibedebate.core.config.skills import SkillsSettings
from vibedebate.repositories.debates.analysis_evidence import AnalysisEvidenceRepository
from vibedebate.repositories.debates.automatic import AutomaticDebateRepository
from vibedebate.repositories.accounts.skills import SkillsRepository
from vibedebate.repositories.cache.read_cache import ReadCache
from vibedebate.repositories.debates.reads import (
    ChatReadRepository,
    CachedChatReadRepository,
    PostgresChatReadRepository,
)
from vibedebate.repositories.debates.context_summary import ChatContextSummaryRepository
from vibedebate.repositories.debates.turn_context import TurnContextRepositoryFactory
from vibedebate.services.debate.analysis import AnalysisService
from vibedebate.services.debate.analysis_events import AnalysisEvents
from vibedebate.services.debate.analysis_grounding import AnalysisGroundingService
from vibedebate.services.debate.automatic import AutomaticDebateService
from vibedebate.services.debate.automatic_policy import (
    AutomaticDifficultyPolicy,
    AutomaticTopicPolicy,
    PracticePolicy,
)
from vibedebate.services.debate.compression import ContextCompressionService
from vibedebate.services.debate.exercises import ExerciseService
from vibedebate.services.debate.progression import ChatProgressPolicy
from vibedebate.services.debate.creation import DebateCreationService
from vibedebate.services.debate.queries import DebateQueryService
from vibedebate.services.debate.archiving import DebateArchiveService
from vibedebate.services.debate.turns import DebateTurnService
from vibedebate.services.debate.web_search import DebateWebSearch
from vibedebate.services.debate.service import DebateService
from vibedebate.services.usage import UsageQuota
from vibedebate.services.user.skills import UserSkillsService

from .ai import AIProviderRegistry


class DebateProvider(AIProviderRegistry):
    @provide(scope=Scope.APP)
    def automatic_settings(self) -> AutomaticDebateSettings:
        return AutomaticDebateSettings()

    practice_policy = provide(PracticePolicy, scope=Scope.APP)
    topic_policy = provide(AutomaticTopicPolicy, scope=Scope.APP)
    difficulty_policy = provide(AutomaticDifficultyPolicy, scope=Scope.APP)
    automatic_intelligence = provide(AutomaticDebateIntelligence, scope=Scope.APP)
    automatic = provide(AutomaticDebateService, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    def skills_settings(self) -> SkillsSettings:
        return SkillsSettings()

    automatic_repository = provide(AutomaticDebateRepository, scope=Scope.REQUEST)
    skills_repository = provide(SkillsRepository, scope=Scope.REQUEST)
    skills = provide(UserSkillsService, scope=Scope.REQUEST)

    usage_quota = provide(UsageQuota, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def analysis_settings_worker(self) -> AnalysisWorkerSettings:
        return AnalysisWorkerSettings()

    analysis_events = provide(AnalysisEvents, scope=Scope.APP)
    evidence_policy = provide(AnalysisEvidencePolicy, scope=Scope.APP)
    evidence_renderer = provide(AnalysisEvidenceRenderer, scope=Scope.APP)
    evidence_repository = provide(AnalysisEvidenceRepository, scope=Scope.APP)
    grounding = provide(AnalysisGroundingService, scope=Scope.APP)
    summary_repository = provide(ChatContextSummaryRepository, scope=Scope.APP)
    context_builder = provide(ChatContextBuilder, scope=Scope.APP)
    compression_policy = provide(ContextCompressionPolicy, scope=Scope.APP)
    compression = provide(ContextCompressionService, scope=Scope.APP)
    context_repositories = provide(TurnContextRepositoryFactory, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def progression(self) -> ChatProgressPolicy:
        return ChatProgressPolicy()

    exercises = provide(ExerciseService, scope=Scope.REQUEST)
    creation = provide(DebateCreationService, scope=Scope.REQUEST)
    queries = provide(DebateQueryService, scope=Scope.REQUEST)
    archives = provide(DebateArchiveService, scope=Scope.REQUEST)
    turns = provide(DebateTurnService, scope=Scope.REQUEST)
    web_search = provide(DebateWebSearch, scope=Scope.APP)
    service = provide(DebateService, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    def reads(
        self, factory: async_sessionmaker[AsyncSession], cache: ReadCache
    ) -> ChatReadRepository:
        return CachedChatReadRepository(PostgresChatReadRepository(factory), cache)

    @provide(scope=Scope.APP)
    async def analyses(
        self,
        factory: async_sessionmaker[AsyncSession],
        analyzer: MessageAnalyzer,
        progression: ChatProgressPolicy,
        reads: ChatReadRepository,
        usage: AIUsageContext,
        references: ReplyReferenceRenderer,
        compression: ContextCompressionService,
        grounding: AnalysisGroundingService,
        settings: AnalysisWorkerSettings,
        quota: UsageQuota,
    ) -> AsyncIterator[AnalysisService]:
        service = AnalysisService(
            factory,
            analyzer,
            progression,
            reads,
            usage,
            references,
            compression,
            grounding,
            settings,
            quota,
        )
        try:
            yield service
        finally:
            await service.close()
