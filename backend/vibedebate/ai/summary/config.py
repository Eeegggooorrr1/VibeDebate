from pydantic import Field
from vibedebate.core.config.base import EnvSettings


class SummarySettings(EnvSettings):
    compression_enabled: bool = True
    compression_trigger_tokens: int = Field(default=10000, ge=1000)
    compression_keep_messages: int = Field(default=8, ge=2)
    compression_min_messages: int = Field(default=6, ge=2)
    compression_batch_chars: int = Field(default=24000, ge=1000)
    compression_summary_chars: int = Field(default=6500, ge=3000, le=12000)

    compression_reference_reserve_chars: int = Field(default=1500, ge=0, le=2000)
    compression_min_batch_chars: int = Field(default=8000, ge=1000)
    compression_bytes_per_token: float = Field(default=5, gt=0, le=8)
    compression_message_overhead: int = Field(default=8, ge=0)
