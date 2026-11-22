from dataclasses import dataclass


@dataclass(frozen=True)
class UsageSettings:
    provider: str
    model: str
    currency: str = "USD"
    is_estimated: bool = True
