from decimal import Decimal

from pydantic import Field, SecretStr, model_validator

from vibedebate.core.config.base import EnvSettings


class GuestProtectionSettings(EnvSettings):
    guest_daily_api_budget_usd: Decimal = Field(
        default=Decimal("5.00"), ge=0, le=1_000_000, decimal_places=9
    )
    guest_deepseek_pricing_model: str = "deepseek-flash"
    guest_deepseek_peak_uncached_input_usd_nanos_per_token: int = Field(default=300, gt=0, le=10**7)
    guest_deepseek_peak_cached_input_usd_nanos_per_token: int = Field(default=6, ge=0, le=10**7)
    guest_deepseek_peak_output_usd_nanos_per_token: int = Field(default=1200, gt=0, le=10**7)
    guest_max_input_utf8_bytes: int = Field(default=4096, ge=1024, le=32768)
    guest_provider_prompt_overhead_token_reserve: int = Field(default=256, ge=64, le=4096)
    guest_protection_redis_timeout_seconds: float = Field(default=2, gt=0, le=5)

    guest_reply_requests_per_ip_per_minute: int = Field(default=12, ge=1)
    guest_reply_requests_per_ip_per_rolling_day: int = Field(default=20, ge=1)
    guest_challenge_requests_per_ip_per_minute: int = Field(default=8, ge=1)
    guest_challenge_requests_global_per_minute: int = Field(default=120, ge=1)
    guest_unverified_replies_per_ip_per_ten_minutes: int = Field(default=3, ge=0)
    guest_unverified_replies_global_per_minute: int = Field(default=25, ge=0)

    guest_altcha_signing_secret: SecretStr | None = None
    guest_altcha_challenge_ttl_seconds: int = Field(default=120, ge=15, le=600)
    guest_altcha_pbkdf2_iterations: int = Field(default=5000, ge=1000, le=20000)
    guest_altcha_minimum_trials: int = Field(default=1000, ge=100, le=10000)
    guest_altcha_maximum_trials: int = Field(default=2000, ge=100, le=20000)

    @property
    def daily_budget_usd_nanos(self) -> int:
        return int(self.guest_daily_api_budget_usd * 1_000_000_000)

    @model_validator(mode="after")
    def validate_guest_protection(self):
        if self.guest_altcha_maximum_trials < self.guest_altcha_minimum_trials:
            raise ValueError("ALTCHA maximum trials must cover the minimum")
        if (
            self.guest_deepseek_peak_cached_input_usd_nanos_per_token
            > self.guest_deepseek_peak_uncached_input_usd_nanos_per_token
        ):
            raise ValueError("Cached input must cost at most uncached input")
        return self
