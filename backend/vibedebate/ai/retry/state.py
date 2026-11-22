from contextlib import contextmanager
from contextvars import ContextVar


class RetryState:
    def __init__(self):
        self._running = ContextVar("ai_retry_running", default=False)
        self._repair = ContextVar("ai_retry_repair", default=False)

    @property
    def active(self) -> bool:
        return self._running.get()

    @property
    def repair_requested(self) -> bool:
        return self._repair.get()

    def request_repair(self, value: bool) -> None:
        self._repair.set(value)

    @contextmanager
    def scope(self):
        running = self._running.set(True)
        repair = self._repair.set(False)

        try:
            yield
        finally:
            self._repair.reset(repair)
            self._running.reset(running)
