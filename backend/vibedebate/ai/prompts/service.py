import json
from typing import Any

from jinja2 import Environment, PackageLoader, StrictUndefined

from vibedebate.ai.content_policy.schema import ContentResponseSchema
from vibedebate.ai.personas.service import PersonaRegistry
from vibedebate.ai.providers.dto import AIMessage
from vibedebate.ai.retry.state import RetryState

from .config import PromptSettings


class PromptRenderer:
    def __init__(
        self,
        settings: PromptSettings,
        personas: PersonaRegistry,
        retry_state: RetryState,
        response_schema: ContentResponseSchema,
    ):
        self.settings = settings
        self.personas = personas
        self.retry_state = retry_state
        self.response_schema = response_schema
        self.environment = Environment(
            loader=PackageLoader(settings.package, settings.directory),
            undefined=StrictUndefined,
            autoescape=settings.autoescape,
            trim_blocks=settings.trim_blocks,
            lstrip_blocks=settings.lstrip_blocks,
        )
        self.environment.policies["json.dumps_kwargs"] = {
            "sort_keys": settings.json_sort_keys,
            "ensure_ascii": settings.json_ensure_ascii,
        }

    def render_template(self, path: str, **variables: Any) -> str:
        return self.environment.get_template(path).render(**variables)

    def plan_task(
        self,
        count: int,
        context: dict[str, Any] | None = None,
    ) -> str:
        return self.render_task("plan", count=count, context=context or {})

    def structured_messages(
        self,
        task: str,
        schema: dict[str, Any],
        context: dict[str, Any],
    ) -> list[AIMessage]:
        if self.retry_state.repair_requested:
            task += self.render_template(self.settings.repair_template)

        return [
            AIMessage(
                role="system",
                content=task
                + "\n"
                + self.render_template(
                    self.settings.output_template,
                    schema=self.response_schema.wrap(schema),
                ),
            ),
            AIMessage(
                role="user",
                content=json.dumps(context, ensure_ascii=False, separators=(",", ":")),
            ),
        ]

    def render_task(
        self,
        name: str,
        **variables: Any,
    ) -> str:
        if name not in self.settings.tasks:
            raise ValueError(f"Unknown prompt task: {name}")

        context = variables.get("context", {})
        if name in ("opponent", "defense", "plan") or (
            name == "suggest" and context.get("side") == "defense"
        ):
            style = context.get("persona", {}).get(
                "style", self.personas.settings.basic_key
            )
            difficulty = context.get("difficulty", 1)
            profile = self.personas.get_persona_profile(style)
            variables.update(
                persona_template=self.personas.identity_template(profile),
                difficulty_template=self.personas.difficulty_template(
                    profile, difficulty
                ),
                experimental_persona=profile.experimental,
                historical_persona=profile.historical,
            )

            if name == "opponent":
                side = context.get("side")

                if side not in self.settings.directions:
                    raise ValueError("Unsupported chat direction")

                variables["direction_template"] = self.settings.direction_path.format(
                    name=side
                )

        return self.render_template(
            self.settings.task_path.format(name=name), **variables
        ).strip()

    def opponent_instruction(
        self,
        context: dict[str, Any],
    ) -> AIMessage:
        turn_context = dict(context)
        assigned_position = turn_context.pop("opponent_position", "")
        return AIMessage(
            role="system",
            content=self.render_task(
                "opponent", context=turn_context, assigned_position=assigned_position
            ),
        )
