from typing import Any


def get_first_missing_error(errors_chain: list[dict[str, Any]]) -> str | None:
    """
    Walks a chain of "value" / "error" items in order and returns the error
    of the first item whose value is missing, or None if all are present.
    None, False and empty strings/containers are treated as missing.
    """
    for item in errors_chain:
        value = item.get("value")
        is_missing = (
            value is None
            or value is False
            or (
                isinstance(value, (str, bytes, list, tuple, dict, set))
                and len(value) == 0
            )
        )
        if is_missing:
            return item.get("error")
    return None


def is_json_object(value: Any) -> bool:
    """True if value is a parsed JSON object (dict)."""
    return isinstance(value, dict)


def all_true(values: list[Any]) -> bool:
    """True if every value is truthy."""
    return all(bool(value) for value in values)


def is_greater_than(
    value: int | float,
    threshold: int | float,
) -> bool:
    """Evaluate whether a numeric value exceeds the threshold."""
    return value > threshold
