from .debates.config import DebateAISettings
from .generation.config import GenerationSettings
from .providers.deepseek.config import DeepSeekSettings
from .retry.config import RetrySettings
from .summary.config import SummarySettings


class AISettings(
    DeepSeekSettings,
    GenerationSettings,
    DebateAISettings,
    RetrySettings,
    SummarySettings,
):
    pass


def create_ai_settings() -> AISettings:
    return AISettings()
