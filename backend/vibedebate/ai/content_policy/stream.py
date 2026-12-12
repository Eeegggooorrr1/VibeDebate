from dataclasses import dataclass, field

from vibedebate.ai.providers.dto import AIChunk

from .config import ContentPolicySettings
from .dto import PolicyStreamState
from .exceptions import AIContentBlockedError


@dataclass
class ContentPolicyStreamFilter:
    settings: ContentPolicySettings
    state: PolicyStreamState = field(default_factory=PolicyStreamState)

    def feed(self, chunk: AIChunk) -> list[AIChunk]:
        state = self.state

        if chunk.usage:
            state.usage = chunk.usage

        if chunk.searching and not state.blocked:
            return [chunk]

        if state.blocked:
            return [AIChunk(usage=chunk.usage)] if chunk.usage else []

        if state.released:
            return [chunk]

        state.pending += chunk.delta
        probe = state.pending.lstrip()

        if probe.startswith(self.settings.blocked_marker):
            state.blocked = True
            return [AIChunk(usage=chunk.usage)] if chunk.usage else []

        if self.settings.blocked_marker.startswith(probe) and not chunk.finished:
            return [AIChunk(usage=chunk.usage)] if chunk.usage else []

        state.released = True

        return [chunk.model_copy(update={"delta": state.pending})]

    def finish(self) -> None:
        if self.state.blocked:
            raise AIContentBlockedError(usage=self.state.usage)
