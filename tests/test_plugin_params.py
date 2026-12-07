import pytest

from core.plugins.params import validate_params


SCHEMA = {
    "amount": {"type": "number", "default": 0.5, "min": 0, "max": 1},
    "count": {"type": "integer", "default": 2, "min": 1, "max": 10},
    "label": {"type": "string", "default": "x"},
    "enabled": {"type": "boolean", "default": True},
}


def test_defaults_and_valid_values():
    assert validate_params(SCHEMA, {}) == {
        "amount": 0.5, "count": 2, "label": "x", "enabled": True}
    assert validate_params(SCHEMA, {"amount": 1})["amount"] == 1.0


def test_type_and_range_errors():
    with pytest.raises(ValueError):
        validate_params(SCHEMA, {"amount": "high"})
    with pytest.raises(ValueError):
        validate_params(SCHEMA, {"amount": 2})
    with pytest.raises(ValueError):
        validate_params(SCHEMA, {"count": 1.5})
    with pytest.raises(ValueError):
        validate_params(SCHEMA, {"unknown": 1})
