from dataclasses import dataclass


@dataclass(frozen=True)
class PromptSettings:
    package: str = "vibedebate.ai"
    directory: str = "templates"
    autoescape: bool = False
    trim_blocks: bool = True
    lstrip_blocks: bool = True
    json_sort_keys: bool = True
    json_ensure_ascii: bool = False
    tasks: tuple[str, ...] = (
        "plan",
        "attack",
        "defense",
        "opponent",
        "analysis",
        "summary",
        "suggest",
        "automatic",
    )
    directions: tuple[str, ...] = ("attack", "defense")
    task_path: str = "tasks/{name}/main.jinja"
    direction_path: str = "directions/{name}.jinja"
    reference_template: str = "components/reply_context.jinja"
    output_template: str = "components/structured_output.jinja"
    repair_template: str = "retry/repair.jinja"
