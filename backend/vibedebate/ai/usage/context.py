from contextlib import contextmanager
from contextvars import ContextVar

from .dto import UsageScope


class AIUsageContext:
    def __init__(self):
        self._scope: ContextVar[UsageScope | None] = ContextVar(
            "llm_usage_scope", default=None
        )

    @property
    def current(self) -> UsageScope | None:
        return self._scope.get()

    @contextmanager
    def scope(
        self,
        user_id,
        operation_type,
        *,
        debate_id=None,
        chat_id=None,
        message_id=None,
    ):
        token = self._scope.set(
            UsageScope(
                user_id=user_id,
                operation_type=operation_type,
                debate_id=debate_id,
                chat_id=chat_id,
                message_id=message_id,
            )
        )

        try:
            yield
        finally:
            self._scope.reset(token)
