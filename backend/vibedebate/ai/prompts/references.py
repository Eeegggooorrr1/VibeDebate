from dataclasses import dataclass
from uuid import UUID

from vibedebate.ai.providers.dto import AIMessage

from .config import PromptSettings
from .service import PromptRenderer


@dataclass
class ReplyReferenceRenderer:
    settings: PromptSettings
    prompts: PromptRenderer

    def build_reply_reference_messages(self, message_id: UUID | None, content: str | None) -> list[AIMessage]:
        if message_id is None or content is None:
            return []

        return [
            AIMessage(
                role="system",
                content=self.prompts.render_template(
                    self.settings.reference_template,
                    reference={
                        "message_id": str(message_id),
                        "role": "assistant",
                        "content": content,
                    },
                ),
            )
        ]
