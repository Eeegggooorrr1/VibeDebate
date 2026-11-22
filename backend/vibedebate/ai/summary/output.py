from dataclasses import dataclass
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from .config import SummarySettings
from .dto import ChatSummary, GeneratedChatSummary, SummaryInput, SummaryPoint


@dataclass
class SummaryOutputValidator:
    settings: SummarySettings

    def restore(
        self, generated: GeneratedChatSummary, source: SummaryInput
    ) -> ChatSummary:
        if any(
            index < 0 or index >= len(source.source_ids)
            for point in generated.points
            for index in point.sources
        ):
            raise AIInvalidResponseError("Summary contains unknown sources")
        result = ChatSummary(
            points=[
                SummaryPoint(
                    kind=point.kind,
                    speaker=point.speaker,
                    claim=point.claim,
                    source_message_ids=list(
                        dict.fromkeys(
                            source.source_ids[index] for index in point.sources
                        )
                    ),
                )
                for point in generated.points
            ],
            current_focus=generated.current_focus,
        )
        if len(result.model_dump_json()) > self.settings.compression_summary_chars:
            raise AIInvalidResponseError("Summary exceeds the requested budget")
        return result
