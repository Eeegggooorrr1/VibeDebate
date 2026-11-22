from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from vibedebate.ai.generation.service import StructuredGenerationService
from vibedebate.ai.prompts.service import PromptRenderer
from vibedebate.ai.providers.dto import AIUsage

from .config import ExerciseSettings
from .dto import Feedback
from .schema import exercise_schema


@dataclass
class ExerciseGenerator:
    generation: StructuredGenerationService
    prompts: PromptRenderer
    settings: ExerciseSettings

    async def generate(
        self, kind: str, context: dict[str, Any]
    ) -> tuple[BaseModel, AIUsage]:
        return await self.generation.generate(
            exercise_schema(kind),
            self.prompts.render_template(self.settings.generate_template, kind=kind),
            context,
        )

    async def feedback(self, context: dict[str, Any]) -> tuple[Feedback, AIUsage]:
        return await self.generation.generate(
            Feedback,
            self.prompts.render_template(self.settings.feedback_template),
            context,
        )
