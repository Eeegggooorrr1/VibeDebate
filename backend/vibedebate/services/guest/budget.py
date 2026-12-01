from dataclasses import dataclass

from vibedebate.ai.providers.dto import AIMessage, AIUsage
from .config import GuestProtectionSettings
from .exceptions import GuestInputTooLargeError, GuestProtectionUnavailableError


@dataclass(frozen=True)
class GuestCostPolicy:
    settings: GuestProtectionSettings
    provider_model: str

    def reserve_for(self, messages: list[AIMessage], max_output_tokens: int) -> int:
        settings = self.settings
        if self.provider_model != settings.guest_deepseek_pricing_model:
            raise GuestProtectionUnavailableError()

        try:
            input_bytes = sum(len(message.content.encode("utf-8")) for message in messages)
        except UnicodeEncodeError as error:
            raise GuestInputTooLargeError() from error
        if input_bytes > settings.guest_max_input_utf8_bytes:
            raise GuestInputTooLargeError()

        input_bound = input_bytes + settings.guest_provider_prompt_overhead_token_reserve
        return (
            input_bound * settings.guest_deepseek_peak_uncached_input_usd_nanos_per_token
            + max_output_tokens * settings.guest_deepseek_peak_output_usd_nanos_per_token
        )

    def bill(self, usage: AIUsage) -> int | None:
        if not usage.reported or usage.input_tokens <= 0:
            return None
        settings = self.settings
        cached = min(usage.cached_input_tokens, usage.input_tokens)
        return (
            (usage.input_tokens - cached)
            * settings.guest_deepseek_peak_uncached_input_usd_nanos_per_token
            + cached * settings.guest_deepseek_peak_cached_input_usd_nanos_per_token
            + usage.output_tokens * settings.guest_deepseek_peak_output_usd_nanos_per_token
        )
