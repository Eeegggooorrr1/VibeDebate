from typing import Annotated, Literal

from pydantic import BaseModel, Field, create_model

from .dto import Kind, Exercise, ExerciseContent


def exercise_schema(kind: Kind) -> type[BaseModel]:

    closed = kind in ("quiz", "order")

    if not closed:
        return create_model(
            f"{kind.title()}Exercise",
            __base__=ExerciseContent,
            kind=(Literal[kind], ...),
        )

    return create_model(
        f"{kind.title()}Exercise",
        __base__=Exercise,
        kind=(Literal[kind], ...),
        items=(
            list[Annotated[str, Field(min_length=1, max_length=250)]],
            Field(min_length=3 if closed else 0, max_length=6 if closed else 0),
        ),
        solution=(
            list[Annotated[int, Field(ge=0, le=5)]],
            Field(
                min_length=1 if closed else 0,
                max_length=1 if kind == "quiz" else 6 if closed else 0,
            ),
        ),
    )
