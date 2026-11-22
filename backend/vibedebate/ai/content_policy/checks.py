from dataclasses import dataclass
from typing import Any

from vibedebate.ai.generation.service import StructuredGenerationService

from .dto import AllowedContent
from .service import ContentPolicyService


@dataclass
class ContentCheckService:
    policy: ContentPolicyService
    generation: StructuredGenerationService

    async def check(self, context: dict[str, Any]) -> None:
        if not self.policy.rules():
            return

        task = self.policy.prompts.render_template(self.policy.settings.check_template)
        await self.generation.generate(AllowedContent, task, context)
