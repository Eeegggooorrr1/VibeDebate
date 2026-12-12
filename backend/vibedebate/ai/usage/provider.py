import asyncio
import logging
from collections.abc import AsyncIterator
from time import monotonic

from vibedebate.ai.content_policy.exceptions import AIContentBlockedError
from vibedebate.ai.providers.dto import AIGenerationOptions, AIStreamOptions
from vibedebate.ai.providers.dto import AIUsage, AIMessage, AIResult, AIChunk
from vibedebate.ai.providers.interfaces import AIProvider

from .config import UsageSettings
from .context import AIUsageContext
from .dto import UsageScope, UsageEvent
from .interfaces import AIUsageRepository
from .pricing import estimate_deepseek_cost


class LoggedAIProvider(AIProvider):
    def __init__(
        self,
        delegate: AIProvider,
        repository: AIUsageRepository,
        context: AIUsageContext,
        settings: UsageSettings,
    ):
        self.delegate = delegate
        self.repository = repository
        self.context = context
        self.settings = settings
        self.logger = logging.getLogger(__name__)

    async def _record(
        self,
        scope: UsageScope | None,
        started: float,
        usage: AIUsage | None,
        status: str,
        model: str,
    ) -> None:
        if scope is None:
            self.logger.error("LLM call has no accounting scope")
            return

        try:
            await self.repository.record(
                UsageEvent(
                    **scope.model_dump(),
                    provider=self.settings.provider,
                    model=model,
                    input_tokens=usage.input_tokens if usage else 0,
                    output_tokens=usage.output_tokens if usage else 0,
                    cached_input_tokens=usage.cached_input_tokens if usage else 0,
                    reasoning_tokens=usage.reasoning_tokens if usage else 0,
                    usage_reported=usage.reported if usage else False,
                    estimated_cost=estimate_deepseek_cost(model, usage),
                    currency=self.settings.currency,
                    is_estimated=self.settings.is_estimated,
                    latency_ms=max(0, round((monotonic() - started) * 1000)),
                    status=status,
                )
            )
        except Exception:
            self.logger.exception("Could not persist LLM usage event")

    async def complete(
        self,
        messages: list[AIMessage],
        *,
        json_output: bool = False,
        options: AIGenerationOptions | None = None,
    ) -> AIResult:
        scope, started, usage, status = (
            self.context.current,
            monotonic(),
            None,
            "failed",
        )

        try:
            result = await self.delegate.complete(
                messages, json_output=json_output, options=options
            )

            usage, status = result.usage, "completed"

            return result
        except asyncio.CancelledError:
            status = "cancelled"

            raise
        except Exception as exc:
            usage = getattr(exc, "usage", None)

            if isinstance(exc, AIContentBlockedError):
                status = "blocked"

            raise
        finally:
            await asyncio.shield(self._record(scope, started, usage, status, self.settings.model))

    async def stream(
        self,
        messages: list[AIMessage],
        *,
        options: AIStreamOptions | None = None,
    ) -> AsyncIterator[AIChunk]:
        scope, started, usage, status = (
            self.context.current,
            monotonic(),
            None,
            "failed",
        )

        try:
            stream = self.delegate.stream(messages, options=options) if options else self.delegate.stream(messages)
            async for chunk in stream:
                if chunk.usage is not None:
                    usage = chunk.usage

                if chunk.finished:
                    status = "completed"

                yield chunk
        except (asyncio.CancelledError, GeneratorExit):
            status = "cancelled"

            raise
        except Exception as exc:
            usage = getattr(exc, "usage", None) or usage

            if isinstance(exc, AIContentBlockedError):
                status = "blocked"

            raise
        finally:
            model = options.model if options else self.settings.model
            await asyncio.shield(self._record(scope, started, usage, status, model))
