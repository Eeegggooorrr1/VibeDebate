from pydantic import BaseModel, ConfigDict, Field


class GuestReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=240)
    argument: str = Field(min_length=1, max_length=1200)
    proof: str | None = Field(default=None, min_length=1, max_length=4096)
