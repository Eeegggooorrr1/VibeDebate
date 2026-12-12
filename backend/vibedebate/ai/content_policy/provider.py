from collections.abc import AsyncIterator
from dataclasses import dataclass

from vibedebate.ai.providers.dto import AIGenerationOptions, AIStreamOptions
from vibedebate.ai.providers.dto import AIMessage, AIResult, AIChunk
from vibedebate.ai.providers.interfaces import AIProvider

from .service import ContentPolicyService
from .stream import ContentPolicyStreamFilter


@dataclass
class ContentPolicyAIProvider(AIProvider):
    source: AIProvider
    policy: ContentPolicyService

    async def complete(
        self,
        messages: list[AIMessage],
        *,
        json_output: bool = False,
        options: AIGenerationOptions | None = None
    ) -> AIResult:
        result = await self.source.complete(
            self.policy.messages(messages, json_output),
            json_output=json_output,
            options=options,
        )

        self.policy.ensure_allowed(result)
        return result

    async def stream(
        self, messages: list[AIMessage], *, options: AIStreamOptions | None = None
    ) -> AsyncIterator[AIChunk]:
        stream_filter = ContentPolicyStreamFilter(self.policy.settings)
        messages = self.policy.messages(messages, False)
        stream = self.source.stream(messages, options=options) if options else self.source.stream(messages)

        async for chunk in stream:
            for visible in stream_filter.feed(chunk):
                yield visible

        stream_filter.finish()
