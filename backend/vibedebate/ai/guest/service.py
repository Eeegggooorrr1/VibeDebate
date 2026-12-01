from dataclasses import dataclass

from vibedebate.ai.content_policy.service import ContentPolicyService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIGenerationOptions, AIMessage, AIResult
from vibedebate.ai.providers.exceptions import AIInvalidResponseError
from vibedebate.ai.providers.interfaces import AIProvider

from .config import GuestDebateSettings


@dataclass
class GuestDebateAI:
    provider: AIProvider
    prompts: PromptRenderer
    settings: GuestDebateSettings
    policy: ContentPolicyService

    def prepare(self, question: str, argument: str) -> list[AIMessage]:
        return self.policy.messages(
            [
                AIMessage(
                    role="system",
                    content=self.prompts.render_template("tasks/guest/reply.jinja"),
                ),
                AIMessage(role="assistant", content=question),
                AIMessage(role="user", content=argument),
            ],
            json_output=False,
        )

    async def reply(self, messages: list[AIMessage]) -> AIResult:
        result = await self.provider.complete(
            messages, options=AIGenerationOptions(max_tokens=self.settings.max_output_tokens)
        )
        self.policy.ensure_allowed(result)
        reply = " ".join(result.content.split())
        if not reply:
            raise AIInvalidResponseError("The guest debate reply is empty", usage=result.usage)
        return result.model_copy(update={"content": reply})
