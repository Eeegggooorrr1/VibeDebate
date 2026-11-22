import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from pydantic import ValidationError

from vibedebate.ai.providers.dto import AIGenerationOptions

from .config import DeepSeekSettings
from ..dto import AIMessage, AIResult, AIChunk, AIUsage
from ..exceptions import (
    AIError,
    AIInvalidResponseError,
    AINotConfiguredError,
    AITransientError,
    AIRequestRejectedError,
)
from ..interfaces import AIProvider


@dataclass
class DeepSeekProvider(AIProvider):
    settings: DeepSeekSettings
    client: httpx.AsyncClient

    @staticmethod
    def _check_status(response: httpx.Response) -> None:
        if response.is_success:
            return
        if response.status_code in (408, 429, 500, 502, 503, 504):

            value = response.headers.get("Retry-After", "")
            try:
                delay = max(0.0, float(value))
            except ValueError:
                try:
                    delay = max(
                        0.0,
                        (
                            parsedate_to_datetime(value) - datetime.now(timezone.utc)
                        ).total_seconds(),
                    )
                except (ValueError, TypeError, OverflowError):
                    delay = None
            raise AITransientError(retry_after=delay)
        raise AIRequestRejectedError()

    def _request(
        self,
        messages: list[AIMessage],
        *,
        stream: bool,
        json_output: bool = False,
        options: AIGenerationOptions | None = None,
    ) -> dict:
        if not self.settings.deepseek_api_key:
            raise AINotConfiguredError()

        body = {
            "model": self.settings.deepseek_model,
            "messages": [m.model_dump() for m in messages],
            "stream": stream,
            "max_tokens": self.settings.ai_max_output_tokens,
            "thinking": {"type": "disabled"},
        }

        if options is not None:
            body.update(options.model_dump(exclude_none=True))

        if stream:
            body["stream_options"] = {"include_usage": True}

        if json_output:
            body["response_format"] = {"type": "json_object"}

        return dict(
            url=self.settings.deepseek_base_url.rstrip("/") + "/chat/completions",
            headers={
                "Authorization": "Bearer "
                + self.settings.deepseek_api_key.get_secret_value()
            },
            json=body,
            timeout=self.settings.ai_timeout_seconds,
        )

    @staticmethod
    def _usage(
        value: dict | None,
    ) -> AIUsage:
        reported = value is not None
        value = value or {}

        return AIUsage(
            reported=reported,
            cached_input_tokens=value.get("prompt_cache_hit_tokens", 0),
            reasoning_tokens=(value.get("completion_tokens_details") or {}).get(
                "reasoning_tokens", 0
            ),
            input_tokens=value.get("prompt_tokens", 0),
            output_tokens=value.get("completion_tokens", 0),
        )

    async def complete(
        self,
        messages: list[AIMessage],
        *,
        json_output: bool = False,
        options: AIGenerationOptions | None = None,
    ) -> AIResult:
        try:
            response = await self.client.post(
                **self._request(
                    messages, stream=False, json_output=json_output, options=options
                )
            )
            self._check_status(response)
            data = response.json()
            choice = data["choices"][0]

            if (
                choice["finish_reason"] != "stop"
                or not choice["message"]["content"].strip()
            ):
                raise AIInvalidResponseError(
                    "AI response is incomplete", usage=self._usage(data.get("usage"))
                )

            return AIResult(
                content=choice["message"]["content"],
                usage=self._usage(data.get("usage")),
            )
        except (httpx.InvalidURL, httpx.UnsupportedProtocol) as exc:
            raise AIRequestRejectedError() from exc
        except httpx.TransportError as exc:
            raise AITransientError() from exc
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            ValidationError,
        ) as exc:
            raise AIInvalidResponseError() from exc

    async def stream(
        self,
        messages: list[AIMessage],
    ) -> AsyncIterator[AIChunk]:
        finished = False

        try:
            async with self.client.stream(
                "POST", **self._request(messages, stream=True)
            ) as response:
                self._check_status(response)

                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue

                    payload = line[5:].strip()

                    if payload == "[DONE]":
                        if not finished:
                            raise AIInvalidResponseError("AI stream ended prematurely")

                        yield AIChunk(finished=True)

                        return

                    chunk, stopped = self._parse_stream_payload(payload)
                    finished = finished or stopped
                    yield chunk

            raise AIInvalidResponseError("AI stream ended prematurely")
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            ValidationError,
        ) as exc:
            raise AIError() from exc

    def _parse_stream_payload(
        self,
        payload: str,
    ) -> tuple[AIChunk, bool]:
        finished = False
        data = json.loads(payload)
        choices = data.get("choices", [])
        delta = ""

        if choices:
            choice = choices[0]
            delta = choice.get("delta", {}).get("content") or ""
            reason = choice.get("finish_reason")

            if reason is not None:
                if reason != "stop":
                    raise AIInvalidResponseError(
                        "AI response is incomplete",
                        usage=self._usage(data.get("usage")),
                    )

                finished = True

        return (
            AIChunk(
                delta=delta,
                usage=self._usage(data["usage"]) if data.get("usage") else None,
            ),
            finished,
        )
