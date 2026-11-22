from vibedebate.core.exceptions import ServiceUnavailableError


class AIError(ServiceUnavailableError):
    code = "ai_unavailable"
    message = "AI operation failed"

    def __init__(
        self,
        *args,
        usage=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.usage = usage


class AIInvalidResponseError(AIError):
    code = "ai_invalid_response"


class AITransientError(AIError):
    def __init__(self, *args, retry_after: float | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.retry_after = retry_after


class AIRequestRejectedError(AIError):
    pass


class AINotConfiguredError(AIError):
    code = "ai_not_configured"
    message = "DeepSeek is not configured"
