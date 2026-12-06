"""Strict structured-output schemas (docs/architecture.md §5, backend.md §6.2).

`strict_schema(Model)` builds the JSON schema sent with `response_format` from the same Pydantic
model that validates the answer. `check_strict(schema)` checks it against OpenAI's strict subset:
every property required, `additionalProperties: false` on every object, null only through a
type union, and only the supported keywords. It runs at startup for every registered schema,
so a schema a provider would reject fails at startup, not in a learner's job.

Limits such as `maxItems` are kept in the schema and enforced again in code by the Pydantic
model, because not every provider enforces them.
"""

import copy
from typing import Any

from pydantic import BaseModel

# Keywords OpenAI's strict mode accepts (plus structural ones).
ALLOWED = {
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "enum",
    "const",
    "anyOf",
    "$ref",
    "$defs",
    "description",
    "minItems",
    "maxItems",
}
# Pydantic emits these; they carry no meaning for the provider and are dropped.
DROPPED = {"title", "default", "examples"}


class StrictSchemaError(ValueError):
    pass


_REGISTRY: dict[str, type[BaseModel]] = {}


def register[M: type[BaseModel]](model: M) -> M:
    """Class decorator: every LLM output model is registered, so startup checks them all."""
    _REGISTRY[model.__name__] = model
    return model


def registered() -> dict[str, type[BaseModel]]:
    return dict(_REGISTRY)


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    schema = copy.deepcopy(model.model_json_schema())
    _fix(schema)
    return schema


def _fix(node: Any) -> None:
    if isinstance(node, dict):
        for key in DROPPED & node.keys():
            del node[key]
        if node.get("type") == "object" or "properties" in node:
            node.setdefault("properties", {})
            node["required"] = list(node["properties"].keys())
            node["additionalProperties"] = False
        for key, value in node.items():
            if key in ("properties", "$defs") and isinstance(value, dict):
                # A mapping of names to schemas: its keys are field/definition names, not
                # keywords, so a field called `title` must not be dropped like the keyword.
                for sub in value.values():
                    _fix(sub)
            else:
                _fix(value)
    elif isinstance(node, list):
        for item in node:
            _fix(item)


def check_strict(schema: dict[str, Any], path: str = "#") -> None:
    if not isinstance(schema, dict):
        raise StrictSchemaError(f"{path}: not an object")
    for key, value in schema.items():
        if key not in ALLOWED:
            raise StrictSchemaError(f"{path}: keyword {key!r} is not in the strict subset")
        if key in ("properties", "$defs"):
            for name, sub in value.items():
                check_strict(sub, f"{path}/{key}/{name}")
        elif key == "items":
            check_strict(value, f"{path}/items")
        elif key == "anyOf":
            for i, sub in enumerate(value):
                check_strict(sub, f"{path}/anyOf/{i}")
    if "properties" in schema:
        if schema.get("additionalProperties") is not False:
            raise StrictSchemaError(f"{path}: additionalProperties must be false")
        if set(schema.get("required", [])) != set(schema["properties"]):
            raise StrictSchemaError(f"{path}: every property must be required")
    elif schema.get("type") == "object":
        raise StrictSchemaError(f"{path}: an object needs explicit properties")


def check_all() -> None:
    for name, model in registered().items():
        try:
            check_strict(strict_schema(model))
        except StrictSchemaError as exc:
            raise StrictSchemaError(f"schema {name}: {exc}") from exc
