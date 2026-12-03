"""Tool input and output validation (Phase 5).

A small, dependency-free JSON-Schema subset validator used to check tool
arguments before a tool runs, plus an output validator that guarantees the
result envelope is well-formed and bounded in size.

Supported keywords: ``type`` (object/string/integer/number/boolean/array),
``properties``, ``required``, ``additionalProperties``, ``enum``, ``default``,
``minimum``/``maximum``, ``minLength``/``maxLength``, ``pattern``, ``items``,
``minItems``/``maxItems``. Numbers/booleans given as strings are coerced.
"""

from __future__ import annotations

import re
from typing import Any

from .errors import ToolValidationError

_TYPE_MAP = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
}


def _fail(path: str, message: str, tool: str | None) -> None:
    where = f"'{path}'" if path else "arguments"
    raise ToolValidationError(f"Invalid {where}: {message}", tool=tool)


def _coerce(value: Any, expected: str) -> Any:
    """Best-effort coercion of LLM-provided scalars."""
    if expected == "integer" and isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    if expected == "number" and isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return value
    if expected == "boolean" and isinstance(value, str):
        low = value.strip().lower()
        if low in {"true", "yes", "1"}:
            return True
        if low in {"false", "no", "0"}:
            return False
    return value


def _check_type(value: Any, expected: str, path: str, tool: str | None) -> Any:
    # bool is a subclass of int in Python - never accept it for numeric types.
    if expected in {"integer", "number"} and isinstance(value, bool):
        _fail(path, f"expected {expected}, got boolean", tool)
    if expected == "integer" and isinstance(value, int):
        return value
    if expected == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    target = _TYPE_MAP[expected]
    if not isinstance(value, target):
        _fail(path, f"expected {expected}, got {type(value).__name__}", tool)
    return value


def _validate(schema: dict, value: Any, path: str, tool: str | None) -> Any:
    if not schema:
        return value

    expected = schema.get("type")
    if expected:
        value = _coerce(value, expected)
        value = _check_type(value, expected, path, tool)

    if "enum" in schema and value not in schema["enum"]:
        _fail(path, f"must be one of {schema['enum']}", tool)

    if expected == "object":
        _validate_object(schema, value, path, tool)
    elif expected == "array":
        item_schema = schema.get("items")
        min_items, max_items = schema.get("minItems"), schema.get("maxItems")
        if min_items is not None and len(value) < min_items:
            _fail(path, f"needs at least {min_items} item(s)", tool)
        if max_items is not None and len(value) > max_items:
            _fail(path, f"allows at most {max_items} item(s)", tool)
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                value[index] = _validate(item_schema, item, f"{path}[{index}]", tool)
    elif expected == "string":
        min_len, max_len = schema.get("minLength"), schema.get("maxLength")
        if min_len is not None and len(value) < min_len:
            _fail(path, f"must be at least {min_len} character(s)", tool)
        if max_len is not None and len(value) > max_len:
            _fail(path, f"must be at most {max_len} character(s)", tool)
        pattern = schema.get("pattern")
        if pattern and not re.search(pattern, value):
            _fail(path, f"must match pattern {pattern!r}", tool)
    elif expected in {"integer", "number"}:
        minimum, maximum = schema.get("minimum"), schema.get("maximum")
        if minimum is not None and value < minimum:
            _fail(path, f"must be >= {minimum}", tool)
        if maximum is not None and value > maximum:
            _fail(path, f"must be <= {maximum}", tool)
    return value


def _validate_object(schema: dict, value: dict, path: str, tool: str | None) -> None:
    properties = schema.get("properties", {})
    for name in schema.get("required", []):
        if name not in value or value[name] is None:
            _fail(path, f"missing required property '{name}'", tool)
    for name, sub_schema in properties.items():
        if name in value and value[name] is not None:
            value[name] = _validate(sub_schema, value[name], name, tool)
        elif "default" in sub_schema:
            value[name] = sub_schema["default"]
    if schema.get("additionalProperties") is False:
        extra = set(value) - set(properties)
        if extra:
            _fail(path, f"unexpected propert(ies): {', '.join(sorted(extra))}", tool)


def validate_arguments(
    schema: dict | None, arguments: dict | None, *, tool: str | None = None
) -> dict:
    """Validate *arguments* against *schema*; return the normalised dict.

    Raises :class:`ToolValidationError` when the arguments violate the schema.
    """
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ToolValidationError("Tool arguments must be a JSON object.", tool=tool)
    if schema:
        _validate(schema, arguments, "", tool)
    return arguments


def validate_result(
    result: Any,
    *,
    tool: str | None = None,
    max_output_bytes: int = 200_000,
):
    """Validate/shape a :class:`~core.tools.base.ToolResult` before it is used."""
    from .base import ToolResult

    if not isinstance(result, ToolResult):
        raise ToolValidationError(
            f"Tool '{tool}' returned an invalid result object.", tool=tool
        )
    if result.ok:
        if not isinstance(result.output, str):
            result.output = str(result.output)
        encoded = result.output.encode("utf-8")
        if len(encoded) > max_output_bytes:
            truncated = encoded[:max_output_bytes].decode("utf-8", errors="ignore")
            result.output = f"{truncated}\n...[output truncated at {max_output_bytes} bytes]"
    else:
        if not result.error:
            result.error = "Tool failed without an error message."
        if not isinstance(result.error, str):
            result.error = str(result.error)
    return result
