from dataclasses import dataclass
from vibedebate.ai.providers.dto import AIMessage
from .config import SummarySettings


@dataclass(frozen=True)
class ContextCompressionPolicy:
    settings: SummarySettings

    def estimate_tokens(self, messages: list[AIMessage]) -> int:
        return sum(
            int(
                len(m.content.encode("utf-8"))
                / self.settings.compression_bytes_per_token
            )
            + self.settings.compression_message_overhead
            for m in messages
        )

    def should_compress(
        self, messages: list[AIMessage], available_messages: int
    ) -> bool:
        return (
            self.settings.compression_enabled
            and available_messages
            >= self.settings.compression_keep_messages
            + self.settings.compression_min_messages
            and self.estimate_tokens(messages)
            >= self.settings.compression_trigger_tokens
        )
