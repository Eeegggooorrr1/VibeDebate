from collections.abc import AsyncIterator
from dataclasses import dataclass

from vibedebate.ai.providers.dto import AIGenerationOptions
from vibedebate.ai.providers.dto import AIMessage, AIResult, AIChunk
from vibedebate.ai.providers.interfaces import AIProvider

from .exceptions import AIContentBlockedError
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

        if (
            self.policy.refusal(result.content)
            or result.content.strip() == self.policy.settings.blocked_marker
        ):
            raise AIContentBlockedError(usage=result.usage)

        return result

    async def stream(self, messages: list[AIMessage]) -> AsyncIterator[AIChunk]:
        stream_filter = ContentPolicyStreamFilter(self.policy.settings)

        async for chunk in self.source.stream(self.policy.messages(messages, False)):
            for visible in stream_filter.feed(chunk):
                yield visible

        stream_filter.finish()
