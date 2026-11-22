from .config import PersonaSettings
from .dto import PersonaProfile


class PersonaRegistry:
    def __init__(self, settings: PersonaSettings):
        self.settings = settings
        self.profiles = {profile.key: profile for profile in settings.profiles}

    def profile(self, style: str) -> PersonaProfile:
        return self.profiles.get(style, self.profiles[self.settings.basic_key])

    def identity_template(self, profile: PersonaProfile) -> str | None:
        return (
            None
            if profile.key == self.settings.basic_key
            else f"{self.settings.root}/{profile.key}/identity.jinja"
        )

    def difficulty_template(self, profile: PersonaProfile, level: int) -> str:
        if level not in profile.levels:
            raise ValueError("Unsupported opponent difficulty")
        return f"{self.settings.root}/{profile.key}/levels/{level}.jinja"

    def context(self, configuration: dict) -> dict[str, str]:
        return {
            "style": self.profile(
                configuration.get("style", self.settings.basic_key)
            ).key
        }
