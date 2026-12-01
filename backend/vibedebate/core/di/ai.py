from vibedebate.ai.summary.input import SummaryInputBuilder
from vibedebate.ai.summary.output import SummaryOutputValidator
from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vibedebate.ai.analysis.config import AnalysisSettings
from vibedebate.ai.analysis.interfaces import MessageAnalyzer
from vibedebate.ai.analysis.service import TemplateMessageAnalyzer
from vibedebate.ai.config import AISettings, create_ai_settings
from vibedebate.ai.content_policy.checks import ContentCheckService
from vibedebate.ai.content_policy.config import ContentPolicySettings
from vibedebate.ai.content_policy.provider import ContentPolicyAIProvider
from vibedebate.ai.content_policy.schema import ContentResponseSchema
from vibedebate.ai.content_policy.service import ContentPolicyService
from vibedebate.ai.debates.config import DebateAISettings
from vibedebate.ai.debates.interfaces import DebateIntelligence
from vibedebate.ai.debates.service import TemplateDebateIntelligence
from vibedebate.ai.exercises.config import ExerciseSettings
from vibedebate.ai.exercises.policy import ExercisePolicy
from vibedebate.ai.exercises.service import ExerciseGenerator
from vibedebate.ai.generation.budget import ContextBudgetPolicy
from vibedebate.ai.generation.config import GenerationSettings
from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.guest.config import GuestDebateSettings
from vibedebate.ai.guest.service import GuestDebateAI
from vibedebate.ai.opponent.config import OpponentSettings
from vibedebate.ai.opponent.service import OpponentReplyService
from vibedebate.ai.personas.config import PersonaSettings
from vibedebate.ai.personas.service import PersonaRegistry
from vibedebate.ai.prompts.config import PromptSettings
from vibedebate.ai.prompts.references import ReplyReferenceRenderer
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.deepseek.config import DeepSeekSettings
from vibedebate.ai.providers.deepseek.service import DeepSeekProvider
from vibedebate.ai.providers.interfaces import AIProvider
from vibedebate.ai.retry.config import RetrySettings
from vibedebate.ai.retry.policy import AIRetryPolicy
from vibedebate.ai.retry.service import AIRetryService
from vibedebate.ai.retry.state import RetryState
from vibedebate.ai.summary.config import SummarySettings
from vibedebate.ai.summary.service import ContextSummarizer
from vibedebate.ai.usage.config import UsageSettings
from vibedebate.ai.usage.context import AIUsageContext
from vibedebate.ai.usage.interfaces import AIUsageRepository
from vibedebate.ai.usage.provider import LoggedAIProvider
from vibedebate.repositories.usage.llm_usage import PostgresAIUsageRepository


class AIProviderRegistry(Provider):
    settings = provide(staticmethod(create_ai_settings), scope=Scope.APP)

    @provide(scope=Scope.APP)
    def prompt_settings(self) -> PromptSettings:
        return PromptSettings()

    @provide(scope=Scope.APP)
    def persona_settings(self) -> PersonaSettings:
        return PersonaSettings()

    @provide(scope=Scope.APP)
    def content_settings(self) -> ContentPolicySettings:
        return ContentPolicySettings()

    @provide(scope=Scope.APP)
    def analysis_settings(self) -> AnalysisSettings:
        return AnalysisSettings()

    @provide(scope=Scope.APP)
    def exercise_settings(self) -> ExerciseSettings:
        return ExerciseSettings()

    @provide(scope=Scope.APP)
    def summary_settings(self, settings: AISettings) -> SummarySettings:
        return settings

    @provide(scope=Scope.APP)
    def opponent_settings(self) -> OpponentSettings:
        return OpponentSettings()

    retry_state = provide(RetryState, scope=Scope.APP)
    usage_context = provide(AIUsageContext, scope=Scope.APP)
    personas = provide(PersonaRegistry, scope=Scope.APP)
    content_schema = provide(ContentResponseSchema, scope=Scope.APP)
    exercise_generator = provide(ExerciseGenerator, scope=Scope.APP)
    prompts = provide(PromptRenderer, scope=Scope.APP)
    references = provide(ReplyReferenceRenderer, scope=Scope.APP)
    content_policy = provide(ContentPolicyService, scope=Scope.APP)
    retry_policy = provide(AIRetryPolicy, scope=Scope.APP)
    retry_service = provide(AIRetryService, scope=Scope.APP)
    context_budget = provide(ContextBudgetPolicy, scope=Scope.APP)
    generation = provide(StructuredGenerationService, scope=Scope.APP)
    content_checks = provide(ContentCheckService, scope=Scope.APP)
    exercise_policy = provide(ExercisePolicy, scope=Scope.APP)
    summary_inputs = provide(SummaryInputBuilder, scope=Scope.APP)
    summary_outputs = provide(SummaryOutputValidator, scope=Scope.APP)
    summary = provide(ContextSummarizer, scope=Scope.APP)
    opponent = provide(OpponentReplyService, scope=Scope.APP)
    intelligence = provide(
        TemplateDebateIntelligence, provides=DebateIntelligence, scope=Scope.APP
    )
    analyzer = provide(
        TemplateMessageAnalyzer, provides=MessageAnalyzer, scope=Scope.APP
    )

    @provide(scope=Scope.APP)
    def deepseek_settings(self, settings: AISettings) -> DeepSeekSettings:
        return settings

    @provide(scope=Scope.APP)
    def generation_settings(self, settings: AISettings) -> GenerationSettings:
        return settings

    @provide(scope=Scope.APP)
    def debate_settings(self, settings: AISettings) -> DebateAISettings:
        return settings

    @provide(scope=Scope.APP)
    def retry_settings(self, settings: AISettings) -> RetrySettings:
        return settings

    @provide(scope=Scope.APP)
    def usage_settings(self, settings: DeepSeekSettings) -> UsageSettings:
        return UsageSettings(provider="deepseek", model=settings.deepseek_model)

    usage_repository = provide(
        PostgresAIUsageRepository, provides=AIUsageRepository, scope=Scope.APP
    )

    deepseek = provide(DeepSeekProvider, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def content_filtered_ai(
        self, provider: DeepSeekProvider, policy: ContentPolicyService
    ) -> ContentPolicyAIProvider:
        return ContentPolicyAIProvider(provider, policy)

    @provide(scope=Scope.APP)
    def guest_debate(
        self, provider: DeepSeekProvider, prompts: PromptRenderer, policy: ContentPolicyService
    ) -> GuestDebateAI:
        return GuestDebateAI(provider, prompts, GuestDebateSettings(), policy)

    @provide(scope=Scope.APP)
    def ai(
        self,
        provider: ContentPolicyAIProvider,
        repository: AIUsageRepository,
        context: AIUsageContext,
        usage_settings: UsageSettings,
    ) -> AIProvider:
        return LoggedAIProvider(
            provider,
            repository,
            context,
            usage_settings,
        )
