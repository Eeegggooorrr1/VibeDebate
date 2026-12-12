from vibedebate.ai.analysis.config import AnalysisSettings
from vibedebate.ai.analysis.service import TemplateMessageAnalyzer as Analyzer
from vibedebate.ai.content_policy.checks import ContentCheckService
from vibedebate.ai.content_policy.config import ContentPolicySettings
from vibedebate.ai.content_policy.provider import (
    ContentPolicyAIProvider as PolicyProvider,
)
from vibedebate.ai.content_policy.schema import ContentResponseSchema
from vibedebate.ai.content_policy.service import ContentPolicyService
from vibedebate.ai.debates.service import TemplateDebateIntelligence as Intelligence
from vibedebate.ai.exercises.config import ExerciseSettings
from vibedebate.ai.exercises.policy import ExercisePolicy
from vibedebate.ai.generation.budget import ContextBudgetPolicy
from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.opponent.config import OpponentSettings
from vibedebate.ai.opponent.service import OpponentReplyService
from vibedebate.ai.personas.config import PersonaSettings
from vibedebate.ai.personas.service import PersonaRegistry
from vibedebate.ai.prompts.config import PromptSettings
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.retry.policy import AIRetryPolicy
from vibedebate.ai.retry.service import AIRetryService
from vibedebate.ai.retry.state import RetryState

retry_state = RetryState()
personas = PersonaRegistry(PersonaSettings())
prompts = PromptRenderer(
    PromptSettings(), personas, retry_state, ContentResponseSchema()
)
policy = ContentPolicyService(ContentPolicySettings(), prompts)
ENV = prompts.environment
TASKS = prompts.settings.tasks
PERSONA_PROFILES = personas.profiles
WEIGHTS = AnalysisSettings().weights
EXERCISE_KINDS = ExerciseSettings().issue_kinds
exercise_kinds = ExercisePolicy(ExerciseSettings()).kinds
render_task = prompts.render_task
structured_messages = prompts.structured_messages
opponent_instruction = prompts.opponent_instruction
BLOCKED_MARKER = policy.settings.blocked_marker
victory_marker = OpponentReplyService(OpponentSettings(), prompts, None).generate_victory_marker


def build_intelligence(provider, settings):
    retry = AIRetryService(AIRetryPolicy(settings), retry_state)
    generation = StructuredGenerationService(
        provider, prompts, ContextBudgetPolicy(settings), policy, retry
    )
    return Intelligence(
        generation, settings, prompts, retry, ContentCheckService(policy, generation)
    )


def build_analyzer(intelligence):
    return Analyzer(
        intelligence.generation, prompts, intelligence.retry, AnalysisSettings()
    )


def policy_provider(source):
    return PolicyProvider(source, policy)
