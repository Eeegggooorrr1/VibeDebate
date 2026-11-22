from dataclasses import dataclass

from .dto import PersonaProfile


@dataclass(frozen=True)
class PersonaSettings:
    basic_key: str = "basic"
    root: str = "personas"
    profiles: tuple[PersonaProfile, ...] = (
        PersonaProfile("basic"),
        PersonaProfile("socratic"),
        PersonaProfile("formal_logician"),
        PersonaProfile("empirical_skeptic"),
        PersonaProfile("manipulator", experimental=True),
        PersonaProfile("simpleton", levels=(1, 2), experimental=True),
        PersonaProfile("kant", historical=True),
        PersonaProfile("heidegger", historical=True),
    )
