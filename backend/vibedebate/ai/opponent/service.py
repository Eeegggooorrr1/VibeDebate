import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from secrets import token_hex

from vibedebate.ai.prompts.service import PromptRenderer
from pydantic import ValidationError

from vibedebate.ai.providers.dto import AIGenerationOptions, AIMessage, AIStreamOptions
from vibedebate.ai.providers.exceptions import AIError
from vibedebate.ai.providers.interfaces import AIProvider

from .config import OpponentSettings
from .dto import OpponentChunk, SearchDecision, SearchEvidence
from .stream import OpponentReplyFilter


@dataclass
class OpponentReplyService:
    settings: OpponentSettings
    prompts: PromptRenderer
    provider: AIProvider

    def generate_victory_marker(self) -> str:
        return self.settings.marker_format.format(
            token=token_hex(self.settings.marker_bytes)
        )

    def build_reply_instruction(self, context: dict) -> AIMessage:
        return self.prompts.opponent_instruction(context)

    async def should_search(self, *, context: dict, argument: str, previous_reply: str) -> bool:
        messages = self._research_messages("search_decision", context, argument, previous_reply)
        try:
            result = await self.provider.complete(
                messages, json_output=True, options=AIGenerationOptions(temperature=0, max_tokens=64)
            )
            return SearchDecision.model_validate_json(result.content).search
        except (AIError, ValidationError):
            return False

    async def research(self, *, context: dict, argument: str, previous_reply: str) -> SearchEvidence | None:
        messages = self._research_messages("search_evidence", context, argument, previous_reply)
        options = AIStreamOptions(web_search=True, max_output_tokens=self.settings.search_evidence_max_output_tokens)
        text = []
        sources = []
        try:
            async for chunk in self.provider.stream(messages, options=options):
                if chunk.delta:
                    text.append(chunk.delta)
                if chunk.finished and chunk.sources and text:
                    sources = [
                        source.model_copy(update={"start_index": None, "end_index": None})
                        for source in chunk.sources
                    ]
        except AIError:
            return None
        return SearchEvidence("".join(text), sources) if sources else None

    def _research_messages(
        self, name: str, context: dict, argument: str, previous_reply: str
    ) -> list[AIMessage]:
        return [
            AIMessage(role="system", content=self.prompts.render_template(f"tasks/opponent/{name}.jinja")),
            AIMessage(role="user", content=json.dumps({
                "date": context["web_search_date"],
                "topic": context["topic"],
                "subtopic": context.get("seed_claim", ""),
                "argument": argument,
                "previous_reply": previous_reply,
            }, ensure_ascii=False)),
        ]

    async def stream_reply(
        self, messages: list[AIMessage], marker: str | None, *, options: AIStreamOptions | None = None
    ) -> AsyncIterator[OpponentChunk]:
        reply_filter = OpponentReplyFilter(marker)

        stream = self.provider.stream(messages, options=options) if options else self.provider.stream(messages)
        async for chunk in stream:
            visible = reply_filter.feed(chunk.delta)

            if chunk.finished:
                tail, won = reply_filter.finish()
                sources = chunk.sources
                if reply_filter.control_started and not won:
                    sources = [
                        source.model_copy(update={"start_index": None, "end_index": None})
                        for source in sources
                    ]
                yield OpponentChunk(
                    delta=visible + tail,
                    usage=chunk.usage,
                    finished=True,
                    user_victory=won,
                    sources=sources,
                )
            else:
                yield OpponentChunk(delta=visible, usage=chunk.usage, searching=chunk.searching)
