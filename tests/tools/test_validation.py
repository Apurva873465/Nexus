"""Phase 5 tests: tool argument/result validation and the JSON-schema subset."""

from __future__ import annotations

import pytest

from core.tools.base import ToolResult
from core.tools.errors import ToolValidationError
from core.tools.validation import validate_arguments, validate_result


def test_validate_arguments_none_becomes_empty_dict():
    assert validate_arguments(None, None) == {}
    assert validate_arguments({"type": "object"}, None) == {}


def test_validate_arguments_rejects_non_object():
    with pytest.raises(ToolValidationError):
        validate_arguments({"type": "object"}, ["not", "a", "dict"])


def test_validate_required_property():
    schema = {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    }
    with pytest.raises(ToolValidationError) as excinfo:
        validate_arguments(schema, {}, tool="t")
    assert "required property 'name'" in excinfo.value.message


def test_validate_coerces_scalar_strings():
    schema = {
        "type": "object",
        "properties": {
            "count": {"type": "integer"},
            "ratio": {"type": "number"},
            "flag": {"type": "boolean"},
        },
    }
    result = validate_arguments(schema, {"count": "5", "ratio": "2.5", "flag": "yes"})
    assert result == {"count": 5, "ratio": 2.5, "flag": True}


def test_validate_rejects_bool_for_numeric():
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}}
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"n": True})


def test_validate_enum_and_additional_properties():
    schema = {
        "type": "object",
        "properties": {"mode": {"type": "string", "enum": ["a", "b"]}},
        "additionalProperties": False,
    }
    assert validate_arguments(schema, {"mode": "a"}) == {"mode": "a"}
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"mode": "c"})
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"mode": "a", "extra": 1})


def test_validate_applies_defaults():
    schema = {
        "type": "object",
        "properties": {"limit": {"type": "integer", "default": 10}},
    }
    assert validate_arguments(schema, {}) == {"limit": 10}


def test_validate_numeric_and_string_bounds():
    schema = {
        "type": "object",
        "properties": {
            "n": {"type": "integer", "minimum": 1, "maximum": 5},
            "s": {"type": "string", "minLength": 2, "maxLength": 4, "pattern": "^[a-z]+$"},
        },
    }
    assert validate_arguments(schema, {"n": 3, "s": "abc"}) == {"n": 3, "s": "abc"}
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"n": 0})
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"n": 6})
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"s": "a"})
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"s": "ABCD"})


def test_validate_array_items_and_bounds():
    schema = {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {"type": "integer"},
                "minItems": 1,
                "maxItems": 3,
            }
        },
    }
    assert validate_arguments(schema, {"items": ["1", "2"]}) == {"items": [1, 2]}
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"items": []})
    with pytest.raises(ToolValidationError):
        validate_arguments(schema, {"items": [1, 2, 3, 4]})


def test_validate_wrong_type_reports_actual():
    schema = {"type": "object", "properties": {"n": {"type": "integer"}}}
    with pytest.raises(ToolValidationError) as excinfo:
        validate_arguments(schema, {"n": {"nested": 1}})
    assert "expected integer" in excinfo.value.message


# --------------------------------------------------------------------------
# validate_result
# --------------------------------------------------------------------------
def test_validate_result_rejects_non_toolresult():
    with pytest.raises(ToolValidationError):
        validate_result("not a result", tool="t")


def test_validate_result_truncates_large_output():
    result = ToolResult.success("x" * 100)
    shaped = validate_result(result, tool="t", max_output_bytes=10)
    assert shaped.output.startswith("x" * 10)
    assert "truncated at 10 bytes" in shaped.output


def test_validate_result_fills_missing_error():
    result = ToolResult(ok=False, error=None)
    shaped = validate_result(result, tool="t")
    assert shaped.error == "Tool failed without an error message."


def test_validate_result_passes_through_ok():
    result = ToolResult.success("fine")
    assert validate_result(result, tool="t") is result
