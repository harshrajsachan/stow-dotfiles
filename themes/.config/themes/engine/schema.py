"""A deliberately small JSON-Schema validator (stdlib only).

The bundled schema uses a conservative subset: type, required, properties,
patternProperties, additionalProperties, enum, const, pattern, minLength,
minItems/maxItems, items, minimum/maximum and local ``$ref`` pointers.
"""

from __future__ import annotations

import re
from typing import Any


def _type_ok(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _resolve_ref(root: dict, ref: str) -> dict:
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    if not isinstance(node, dict):
        raise ValueError(f"$ref does not point to an object: {ref}")
    return node


def validate(instance: Any, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    root = root if root is not None else schema
    errors: list[str] = []

    if "$ref" in schema:
        target = _resolve_ref(root, schema["$ref"])
        return validate(instance, target, root, path)

    expected = schema.get("type")
    if expected is not None:
        if isinstance(expected, list):
            if not any(_type_ok(instance, item) for item in expected):
                errors.append(f"{path}: expected one of {expected}, got {type(instance).__name__}")
                return errors
        elif not _type_ok(instance, expected):
            errors.append(f"{path}: expected {expected}, got {type(instance).__name__}")
            return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: expected one of {schema['enum']!r}, got {instance!r}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']}")
        if "pattern" in schema and re.fullmatch(schema["pattern"], instance) is None:
            errors.append(f"{path}: does not match {schema['pattern']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(validate(item, item_schema, root, f"{path}[{index}]"))

    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        pattern_properties = schema.get("patternProperties", {})
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                errors.append(f"{path}: missing required property {key!r}")
        for key, value in instance.items():
            matched = False
            child_schema = properties.get(key)
            if isinstance(child_schema, dict):
                matched = True
                errors.extend(validate(value, child_schema, root, f"{path}.{key}"))
            for pattern, item_schema in pattern_properties.items():
                if re.fullmatch(pattern, key) is None:
                    continue
                matched = True
                if isinstance(item_schema, dict):
                    errors.extend(validate(value, item_schema, root, f"{path}.{key}"))
            if not matched:
                additional = schema.get("additionalProperties", True)
                if additional is False:
                    errors.append(f"{path}: unexpected property {key!r}")
                elif isinstance(additional, dict):
                    errors.extend(validate(value, additional, root, f"{path}.{key}"))

    return errors
