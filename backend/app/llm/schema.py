"""Turn a Pydantic model into a JSON Schema that OpenAI's strict mode accepts.

Strict mode (Structured Outputs) makes the API guarantee the output matches the
schema. Its rules (docs checked 2026-11-24):
- every object lists ALL its properties in `required`
- every object has `additionalProperties: false`
- optional values are expressed as nullable (anyOf with {"type": "null"})

We also strip keywords the docs were unclear about (min/max, format, default,
title). Pydantic still enforces those after the response arrives, so nothing is
lost: the API keeps the shape right, and Pydantic checks the details.
"""

from typing import Any

from pydantic import BaseModel

_DROP = {
    "title",
    "default",
    "format",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "pattern",
    "minItems",
    "maxItems",
}


def _clean(node: Any) -> Any:
    if isinstance(node, list):
        return [_clean(item) for item in node]
    if not isinstance(node, dict):
        return node

    out = {k: _clean(v) for k, v in node.items() if k not in _DROP}
    if "$ref" in out:
        # A $ref must stand alone; keep only the reference.
        return {"$ref": out["$ref"]}
    if out.get("type") == "object" and "properties" in out:
        out["required"] = list(out["properties"])
        out["additionalProperties"] = False
    return out


def strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    return _clean(model.model_json_schema())
