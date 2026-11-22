from dataclasses import dataclass, field


@dataclass(frozen=True)
class AnalysisSettings:
    temperature: float = 0
    evidence_max_chars: int = 10000
    evidence_max_messages: int = 8
    evidence_initial_messages: int = 2
    evidence_template: str = "components/analysis_evidence.jinja"
    weights: dict[str, int] = field(
        default_factory=lambda: dict(
            claim_clarity=10,
            relevance=15,
            logical_validity=20,
            evidence_quality=15,
            factual_accuracy=10,
            conceptual_precision=10,
            counterargument_handling=15,
            calibration=5,
        )
    )
