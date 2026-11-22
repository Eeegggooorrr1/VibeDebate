from .dto import ChatSummary, SummaryInput


class SummaryInputBuilder:
    def build(
        self, context: dict, messages: list[dict], previous: ChatSummary | None
    ) -> SummaryInput:
        source_ids = tuple(
            dict.fromkeys(
                [message["id"] for message in messages]
                + (
                    [
                        source
                        for point in previous.points
                        for source in point.source_message_ids
                    ]
                    if previous
                    else []
                )
            )
        )
        indices = {source: index for index, source in enumerate(source_ids)}
        old = (
            dict(
                points=[
                    dict(
                        kind=point.kind,
                        speaker=point.speaker,
                        claim=point.claim,
                        sources=[
                            indices[source] for source in point.source_message_ids
                        ],
                    )
                    for point in previous.points
                ],
                current_focus=previous.current_focus,
            )
            if previous
            else None
        )
        return SummaryInput(
            context={
                key: context[key]
                for key in ("topic", "side", "seed_claim")
                if key in context
            },
            messages=[
                dict(
                    source=indices[message["id"]],
                    role=message["role"],
                    content=message["content"],
                )
                for message in messages
            ],
            previous_summary=old,
            source_ids=source_ids,
        )
