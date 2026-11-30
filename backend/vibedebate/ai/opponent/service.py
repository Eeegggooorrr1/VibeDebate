from collections.abc import AsyncIterator
from dataclasses import dataclass
from secrets import token_hex

from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIMessage
from vibedebate.ai.providers.interfaces import AIProvider

from .config import OpponentSettings
from .dto import OpponentChunk
from .stream import OpponentReplyFilter


@dataclass
class OpponentReplyService:
    settings: OpponentSettings
    prompts: PromptRenderer
    provider: AIProvider

    def generate_victory_marker(self) -> str:
        return self.settings.marker_format.format(
            token=token_hex(self.settings.marker_bytes)
        )

    def build_reply_instruction(self, context: dict) -> AIMessage:
        return self.prompts.opponent_instruction(context)

    async def stream_reply(
        self, messages: list[AIMessage], marker: str | None
    ) -> AsyncIterator[OpponentChunk]:
        reply_filter = OpponentReplyFilter(marker)

        async for chunk in self.provider.stream(messages):
            visible = reply_filter.feed(chunk.delta)

            if chunk.finished:
                tail, won = reply_filter.finish()
                yield OpponentChunk(
                    delta=visible + tail,
                    usage=chunk.usage,
                    finished=True,
                    user_victory=won,
                )
            else:
                yield OpponentChunk(delta=visible, usage=chunk.usage)
