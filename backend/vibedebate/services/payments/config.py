from decimal import Decimal
from datetime import timedelta
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import SettingsConfigDict

from vibedebate.core.config.base import EnvSettings


POST_RETRY_WINDOW = timedelta(hours=23)


class PaymentSettings(EnvSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, hide_input_in_errors=True)

    yookassa_shop_id: str | None = Field(default=None, pattern=r"^\d+$")
    yookassa_secret_key: SecretStr | None = None
    yookassa_return_origin: str | None = None
    yookassa_webhook_secret: SecretStr | None = None
    yookassa_test_price_rub: Decimal = Field(
        default=Decimal("2.00"), ge=1, max_digits=10, decimal_places=2
    )
    yookassa_timeout_seconds: float = Field(default=10, gt=0)
    yookassa_receipt_vat_code: int | None = Field(default=None, gt=0)
    yookassa_receipt_tax_system_code: int | None = Field(default=None, ge=1, le=6)
    payment_reconcile_interval_seconds: float = Field(default=5, gt=0)
    payment_retry_initial_seconds: int = Field(default=30, gt=0)
    payment_retry_max_seconds: int = Field(default=1200, gt=0)
    payment_receipt_review_after_hours: int = Field(default=72, gt=0)

    @model_validator(mode="after")
    def validate_checkout(self):
        if not (self.yookassa_shop_id or self.yookassa_secret_key):
            return self
        if not (
            self.yookassa_shop_id
            and self.yookassa_secret_key
            and self.yookassa_return_origin
        ):
            raise ValueError(
                "Set the YooKassa shop ID, test key and return origin together"
            )
        if not self.yookassa_secret_key.get_secret_value().startswith("test_"):
            raise ValueError("YooKassa checkout requires a test shop key")

        origin = urlsplit(self.yookassa_return_origin)
        if (
            not origin.hostname
            or origin.username
            or origin.password
            or origin.path not in ("", "/")
            or origin.query
            or origin.fragment
            or (
                origin.scheme != "https"
                and not (
                    origin.scheme == "http"
                    and origin.hostname in ("localhost", "127.0.0.1", "::1")
                )
            )
        ):
            raise ValueError(
                "YooKassa return origin must be HTTPS or HTTP on localhost"
            )
        if self.yookassa_webhook_secret:
            secret = self.yookassa_webhook_secret.get_secret_value()
            if len(secret) < 32 or not all(
                c.isascii() and (c.isalnum() or c in "-_") for c in secret
            ):
                raise ValueError(
                    "Use a URL-safe YooKassa webhook secret of at least 32 characters"
                )
        return self

    @property
    def enabled(self) -> bool:
        return self.yookassa_shop_id is not None
