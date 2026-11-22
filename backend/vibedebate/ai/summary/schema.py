from typing import Annotated
from pydantic import Field, create_model
from .dto import GeneratedSummaryPoint, GeneratedChatSummary


def summary_schema(source_count: int):
    point = create_model(
        "GeneratedSummaryPoint",
        __base__=GeneratedSummaryPoint,
        sources=(
            list[Annotated[int, Field(ge=0, lt=source_count)]],
            Field(min_length=1, max_length=3),
        ),
    )
    return create_model(
        "GeneratedChatSummary",
        __base__=GeneratedChatSummary,
        points=(list[point], Field(min_length=1, max_length=12)),
    )
