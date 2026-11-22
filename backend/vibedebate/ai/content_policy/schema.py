from typing import Any


class ContentResponseSchema:
    def wrap(self, schema: dict[str, Any]) -> dict[str, Any]:
        response_schema = dict(schema)
        definitions = response_schema.pop("$defs", None)
        response_schema = {
            "anyOf": [
                response_schema,
                {
                    "type": "object",
                    "properties": {"content_blocked": {"const": True}},
                    "required": ["content_blocked"],
                    "additionalProperties": False,
                },
            ]
        }
        if definitions:
            response_schema["$defs"] = definitions
        return response_schema
