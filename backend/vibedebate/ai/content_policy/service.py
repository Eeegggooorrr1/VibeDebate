from dataclasses import dataclass

from pydantic import ValidationError

from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIMessage, AIResult

from .config import ContentPolicySettings
from .dto import ContentRefusal
from .exceptions import AIContentBlockedError


@dataclass
class ContentPolicyService:
    settings: ContentPolicySettings
    prompts: PromptRenderer

    def rules(self) -> str:
        return self.prompts.render_template(self.settings.rules_template).strip()

    def refusal(self, content: str) -> bool:
        try:
            ContentRefusal.model_validate_json(content)

            return True
        except ValidationError:
            return False

    def ensure_allowed(self, result: AIResult) -> None:
        if self.refusal(result.content) or result.content.strip() == self.settings.blocked_marker:
            raise AIContentBlockedError(usage=result.usage)

    def messages(self, messages: list[AIMessage], json_output: bool) -> list[AIMessage]:
        rules = self.rules()

        if not rules:
            return messages

        instruction = self.prompts.render_template(
            self.settings.instruction_template,
            prohibited=rules,
            json_output=json_output,
        )

        if messages and messages[0].role == "system":
            return [
                messages[0].model_copy(
                    update={"content": messages[0].content + "\n\n" + instruction}
                ),
                *messages[1:],
            ]

        return [AIMessage(role="system", content=instruction), *messages]
