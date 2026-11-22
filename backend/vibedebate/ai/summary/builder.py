from dataclasses import dataclass
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIMessage
from .dto import SummaryState


@dataclass
class ChatContextBuilder:
    prompts: PromptRenderer

    def tail(self, history, state: SummaryState | None) -> list[AIMessage]:
        boundary = (
            state.covered_through_sequence_no
            if state
            and history
            and state.covered_through_sequence_no < history[-1].sequence_no
            else 0
        )
        return [
            AIMessage(role=message.role, content=message.content)
            for message in history
            if message.sequence_no > boundary
        ]

    def build(self, history, state: SummaryState | None) -> list[AIMessage]:
        tail = self.tail(history, state)
        if (
            state
            and history
            and state.covered_through_sequence_no < history[-1].sequence_no
        ):
            return [
                AIMessage(
                    role="system",
                    content=self.prompts.render_template(
                        "components/chat_summary.jinja",
                        summary=state.summary.model_dump(),
                    ),
                )
            ] + tail
        return tail
