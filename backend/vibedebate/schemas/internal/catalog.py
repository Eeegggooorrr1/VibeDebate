from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PersonaConfiguration(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    base_prompt_config: dict[str, Any]
    available_difficulties: list[int]
