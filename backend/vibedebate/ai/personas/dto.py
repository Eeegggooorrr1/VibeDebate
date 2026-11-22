from dataclasses import dataclass


@dataclass(frozen=True)
class PersonaProfile:
    key: str
    levels: tuple[int, ...] = (1, 2, 3)
    experimental: bool = False
    historical: bool = False
