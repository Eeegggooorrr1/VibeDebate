from pydantic import Field
from vibedebate.core.config.base import EnvSettings


class SummarySettings(EnvSettings):
    compression_enabled: bool = True
    compression_trigger_tokens: int = Field(default=10000, ge=1000, validation_alias="COMPRESSION_TRIGGER_ESTIMATED_INPUT_TOKENS")
    compression_keep_messages: int = Field(default=8, ge=2, validation_alias="COMPRESSION_KEEP_RECENT_MESSAGE_COUNT")
    compression_min_messages: int = Field(default=6, ge=2, validation_alias="COMPRESSION_MIN_MESSAGES_PER_SUMMARY")
    compression_batch_chars: int = Field(default=24000, ge=1000, validation_alias="COMPRESSION_MAX_BATCH_CHARACTERS")
    compression_summary_chars: int = Field(default=6500, ge=3000, le=12000, validation_alias="COMPRESSION_MAX_SUMMARY_CHARACTERS")

    compression_reference_reserve_chars: int = Field(default=1500, ge=0, le=2000, validation_alias="COMPRESSION_REPLY_REFERENCE_RESERVE_CHARACTERS")
    compression_min_batch_chars: int = Field(default=8000, ge=1000, validation_alias="COMPRESSION_MIN_BATCH_CHARACTERS")
    compression_bytes_per_token: float = Field(default=5, gt=0, le=8, validation_alias="COMPRESSION_ESTIMATED_BYTES_PER_TOKEN")
    compression_message_overhead: int = Field(default=8, ge=0, validation_alias="COMPRESSION_ESTIMATED_OVERHEAD_TOKENS_PER_MESSAGE")
