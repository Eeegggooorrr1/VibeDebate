from vibedebate.core.exceptions import UnprocessableEntityError


class ContextLimitExceededError(UnprocessableEntityError):
    code = "context_limit_exceeded"
    message = "Chat context limit reached"
