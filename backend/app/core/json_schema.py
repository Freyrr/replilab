"""Schemi JSON ricavati dai soli esempi osservati."""

from typing import Any

from app.core.redaction import redact_text

Schema = dict[str, Any]


def infer_schema(value: Any) -> Schema:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if isinstance(value, list):
        items: Schema = {}
        for item in value:
            items = merge_schemas(items, infer_schema(item))
        return {"type": "array", "items": items}
    properties: dict[str, Schema] = {}
    for key, item in value.items():
        # Un nome come `utente@example.com` è un dato, non un campo.
        name = redact_text(str(key))
        properties[name] = merge_schemas(properties.get(name), infer_schema(item))
    return {"type": "object", "properties": properties, "required": sorted(properties)}


def _types(schema: Schema) -> set[str]:
    kind = schema.get("type", [])
    return {kind} if isinstance(kind, str) else set(kind)


def merge_schemas(left: Schema | None, right: Schema | None) -> Schema:
    """Unione di due schemi: resta obbligatorio solo ciò che è sempre presente."""
    if not left:
        return right or {}
    if not right:
        return left
    types = _types(left) | _types(right)
    if {"integer", "number"} <= types:
        types.discard("integer")
    merged: Schema = {"type": min(types) if len(types) == 1 else sorted(types)}
    if "array" in types:
        merged["items"] = merge_schemas(left.get("items"), right.get("items"))
    if "object" in types:
        a, b = left.get("properties", {}), right.get("properties", {})
        merged["properties"] = {
            key: merge_schemas(a.get(key), b.get(key)) for key in sorted({*a, *b})
        }
        required = [set(s.get("required", [])) for s in (left, right) if "object" in _types(s)]
        merged["required"] = sorted(set.intersection(*required))
    return merged
