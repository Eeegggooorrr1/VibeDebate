from dataclasses import dataclass
from decimal import Decimal

from vibedebate.ai.providers.dto import AIUsage


@dataclass(frozen=True)
class PeakPrice:
    uncached_input: int
    cached_input: int
    output: int

    def estimate(self, usage: AIUsage) -> Decimal:
        cached = min(usage.cached_input_tokens, usage.input_tokens)
        nanos = (
            (usage.input_tokens - cached) * self.uncached_input
            + cached * self.cached_input
            + usage.output_tokens * self.output
        )
        return Decimal(nanos).scaleb(-9)


FLASH_PEAK = PeakPrice(300, 6, 1200)
PRO_PEAK = PeakPrice(1320, 44, 3960)


def estimate_deepseek_cost(model: str, usage: AIUsage | None) -> Decimal | None:
    if usage is None or not usage.reported:
        return None
    if model in ("deepseek-flash", "deepseek-v4-flash", "deepseek-v4-flash-vision-exp"):
        return FLASH_PEAK.estimate(usage)
    if model == "deepseek-v4-pro":
        return PRO_PEAK.estimate(usage)
    return None
