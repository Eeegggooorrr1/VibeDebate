from pydantic import Field, SecretStr

from vibedebate.core.config.base import EnvSettings


class DeepSeekSettings(EnvSettings):
    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = Field(min_length=1)
    deepseek_model: str = Field(min_length=1)
    ai_timeout_seconds: float = Field(default=90, gt=0, le=600, validation_alias="DEEPSEEK_REQUEST_TIMEOUT_SECONDS")
    ai_max_output_tokens: int = Field(default=4096, ge=256, le=32768, validation_alias="DEEPSEEK_DEFAULT_MAX_OUTPUT_TOKENS")
