"""Validate plugin parameter values against a manifest schema."""
from __future__ import annotations


def validate_params(schema: dict, values: dict) -> dict:
    if not isinstance(schema, dict):
        return dict(values or {})
    if not isinstance(values, dict):
        raise ValueError("parameters must be a JSON object")
    unknown = sorted(set(values) - set(schema))
    if unknown:
        raise ValueError(f"unknown parameters: {', '.join(unknown)}")
    result = {}
    for key, spec in schema.items():
        spec = spec or {}
        if key in values:
            value = values[key]
        elif "default" in spec:
            value = spec["default"]
        else:
            raise ValueError(f"missing parameter: {key}")
        kind = spec.get("type", "number")
        if kind in ("number", "integer"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{key} must be a number")
            if kind == "integer" and int(value) != value:
                raise ValueError(f"{key} must be an integer")
            value = float(value) if kind == "number" else int(value)
            if "min" in spec and value < spec["min"]:
                raise ValueError(f"{key} is below minimum {spec['min']}")
            if "max" in spec and value > spec["max"]:
                raise ValueError(f"{key} is above maximum {spec['max']}")
        elif kind == "string":
            if not isinstance(value, str):
                raise ValueError(f"{key} must be a string")
        elif kind == "boolean":
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false")
        else:
            raise ValueError(f"{key} has invalid type {kind}")
        result[key] = value
    return result
