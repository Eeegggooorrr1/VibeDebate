from dataclasses import dataclass
from importlib.resources import files


@dataclass(frozen=True)
class RedisCacheScripts:
    generations: str
    publish: str

    @classmethod
    def load(cls) -> "RedisCacheScripts":
        directory = files(__package__).joinpath("scripts")
        return cls(
            generations=directory.joinpath("generations.lua").read_text(
                encoding="utf-8"
            ),
            publish=directory.joinpath("publish.lua").read_text(encoding="utf-8"),
        )
