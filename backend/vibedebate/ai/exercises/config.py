from dataclasses import dataclass, field

from .dto import Kind


@dataclass(frozen=True)
class ExerciseSettings:
    issue_kinds: dict[str, tuple[Kind, ...]] = field(
        default_factory=lambda: {
            "unclear_claim": ("rewrite", "coach"),
            "claim_shift": ("quiz", "rewrite"),
            "irrelevance": ("quiz", "coach"),
            "unsupported_inference": ("order", "premise", "rewrite"),
            "contradiction": ("order", "quiz"),
            "false_dilemma": ("premise", "rewrite"),
            "hasty_generalization": ("quiz", "rewrite"),
            "straw_man": ("rewrite", "coach"),
            "ad_hominem": ("quiz", "rewrite"),
            "circular_reasoning": ("order", "premise"),
            "equivocation": ("quiz", "rewrite"),
            "causal_error": ("premise", "quiz"),
            "weak_evidence": ("quiz", "coach"),
            "unanswered_objection": ("rewrite", "coach"),
            "overclaiming": ("rewrite", "quiz"),
            "burden_shift": ("quiz", "coach"),
            "appeal_to_authority": ("quiz", "premise"),
        }
    )
    fallback_kinds: tuple[Kind, ...] = ("rewrite",)
    generate_template: str = "tasks/exercise/generate.jinja"
    feedback_template: str = "tasks/exercise/check.jinja"
