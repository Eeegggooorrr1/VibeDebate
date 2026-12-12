import json
from dataclasses import dataclass, field

from pydantic import ValidationError

from vibedebate.ai.providers.dto import AIChunk, AISource, AIUsage
from vibedebate.ai.providers.exceptions import AIInvalidResponseError


@dataclass
class DeepSeekSearchStream:
    sources: dict[tuple[str, int | None, int | None], AISource] = field(default_factory=dict)
    search_results: dict[str, AISource] = field(default_factory=dict)

    def parse(self, payload: str) -> AIChunk | None:
        event = json.loads(payload)
        kind = event.get("type")
        if kind == "response.output_text.delta":
            return AIChunk(delta=event.get("delta") or "")
        if kind == "response.web_search_call.searching":
            return AIChunk(searching=True)
        if kind == "response.output_text.annotation.added":
            self._source(event.get("annotation"))
        if kind == "response.output_item.done":
            self._search_results(event.get("item") or {})
        if kind in {"response.completed", "response.incomplete", "response.failed", "error"}:
            response = event.get("response") or {}
            usage = self._usage(response.get("usage"))
            if kind != "response.completed":
                raise AIInvalidResponseError("Incomplete web-search response", usage=usage)
            for item in response.get("output") or []:
                self._search_results(item)
                if item.get("type") == "message":
                    for part in item.get("content") or []:
                        for annotation in part.get("annotations") or []:
                            self._source(annotation)
            return AIChunk(
                finished=True, usage=usage, sources=list(self.sources.values() or self.search_results.values())
            )
        return None

    def _source(self, annotation: dict | None) -> None:
        if not annotation or annotation.get("type") != "url_citation" or len(self.sources) >= 8:
            return
        url = annotation.get("url")
        try:
            source = AISource(
                url=url,
                title=(annotation.get("title") or url or "")[:400],
                start_index=annotation.get("start_index"),
                end_index=annotation.get("end_index"),
            )
        except (ValidationError, TypeError):
            return
        self.sources.setdefault((str(source.url), source.start_index, source.end_index), source)

    def _search_results(self, item: dict) -> None:
        if item.get("type") != "web_search_call" or item.get("status") != "completed":
            return
        for result in (item.get("action") or {}).get("sources") or item.get("sources") or []:
            if len(self.search_results) >= 4:
                return
            url = result.get("url")
            try:
                source = AISource(url=url, title=(result.get("title") or url or "")[:400])
            except (ValidationError, TypeError):
                continue
            self.search_results.setdefault(str(source.url), source)

    @staticmethod
    def _usage(usage: dict | None) -> AIUsage | None:
        if usage is None:
            return None
        return AIUsage(
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cached_input_tokens=(usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
            reasoning_tokens=(usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
        )
