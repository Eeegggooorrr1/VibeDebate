import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator
from time import time
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncEngine

from vibedebate.core.config.analysis_worker import AnalysisWorkerSettings
from vibedebate.core.exceptions import ServiceUnavailableError
from vibedebate.schemas.internal.analysis_event import (
    ANALYSIS_EVENT_CHANNEL,
    AnalysisEvent,
)

logger = logging.getLogger(__name__)


class AnalysisEvents:
    def __init__(self, engine: AsyncEngine, settings: AnalysisWorkerSettings):
        self.engine = engine
        self.settings = settings
        self.connected = False
        self.subscribers: dict[UUID, set[asyncio.Queue[AnalysisEvent | None]]] = (
            defaultdict(set)
        )

    async def listen_for_analysis_notifications(self) -> None:
        while True:
            try:
                async with self.engine.connect() as connection:
                    raw = (await connection.get_raw_connection()).driver_connection
                    closed = asyncio.Event()

                    def terminated(_connection):
                        closed.set()

                    raw.add_termination_listener(terminated)
                    try:
                        await raw.add_listener(ANALYSIS_EVENT_CHANNEL, self._dispatch_analysis_notification)
                        self.connected = True
                        await closed.wait()
                    finally:
                        raw.remove_termination_listener(terminated)
                        if not raw.is_closed():
                            await raw.remove_listener(
                                ANALYSIS_EVENT_CHANNEL, self._dispatch_analysis_notification
                            )
            except Exception:
                logger.warning("Analysis event listener disconnected", exc_info=True)
            finally:
                self.connected = False
                for queues in self.subscribers.values():
                    for queue in queues:
                        self._disconnect(queue)

            await asyncio.sleep(self.settings.listener_retry_seconds)

    def _dispatch_analysis_notification(self, _connection, _pid, _channel, payload):
        try:
            event = AnalysisEvent.model_validate_json(payload)
        except ValidationError:
            return
        for queue in self.subscribers.get(event.chat_id, ()):
            if queue.full():
                self._disconnect(queue)
            else:
                queue.put_nowait(event)

    @staticmethod
    def _disconnect(queue: asyncio.Queue) -> None:
        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(None)

    def stream_chat_analysis_events(self, chat_id: UUID, expires_at: int | None) -> AsyncIterator[str]:
        if not self.connected:
            raise ServiceUnavailableError("Analysis stream unavailable")
        return self._iterate_chat_analysis_events(chat_id, expires_at)

    async def _iterate_chat_analysis_events(self, chat_id: UUID, expires_at: int | None) -> AsyncIterator[str]:
        duration = self.settings.stream_duration_seconds
        if expires_at is not None:
            duration = min(duration, expires_at - time())
        if not self.connected or duration <= 0:
            return
        queue: asyncio.Queue[AnalysisEvent | None] = asyncio.Queue(
            self.settings.stream_buffer
        )
        self.subscribers[chat_id].add(queue)
        deadline = asyncio.get_running_loop().time() + duration
        try:
            yield "event: ready\ndata: {}\n\n"
            while (remaining := deadline - asyncio.get_running_loop().time()) > 0:
                try:
                    event = await asyncio.wait_for(
                        queue.get(),
                        min(remaining, self.settings.stream_heartbeat_seconds),
                    )
                except TimeoutError:
                    if asyncio.get_running_loop().time() < deadline:
                        yield ": heartbeat\n\n"
                    continue
                if event is None or asyncio.get_running_loop().time() >= deadline:
                    return
                yield f"event: analysis_ready\ndata: {event.model_dump_json()}\n\n"
        finally:
            self.subscribers[chat_id].remove(queue)
            if not self.subscribers[chat_id]:
                del self.subscribers[chat_id]
