from dataclasses import dataclass


@dataclass(frozen=True)
class ContentPolicySettings:
    blocked_marker: str = "[[VD_CONTENT_BLOCKED]]"
    rules_template: str = "policy/prohibited.jinja"
    instruction_template: str = "policy/instruction.jinja"
    check_template: str = "tasks/content_check.jinja"
