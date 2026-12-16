import operator
import re
from collections.abc import Callable
from dataclasses import dataclass, asdict
from decimal import Decimal, InvalidOperation
from typing import Any
from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_fields import (
    PACKET_FIELDS,
    PacketFieldValue,
    get_packet_field,
)


@dataclass(frozen=True)
class PacketPredicate:
    """
    A filtering condition applied to an individual packet.

    The operand may be static or an unresolved evidence
    reference.

    Dynamic operands must be resolved before runtime
    predicate preparation.
    """

    field: str
    operator: str
    value: Any = None

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
    ) -> "PacketPredicate":
        """
        Parse a declarative predicate definition.

        Mapping operands represent dynamic evidence
        references.
        """
        if not isinstance(data, dict):
            raise ValueError("Packet predicate must be a mapping")

        try:
            predicate = cls(**data)

        except TypeError as exc:
            raise ValueError(f"Invalid packet predicate: {exc}") from exc

        if isinstance(predicate.value, dict):
            return cls(
                field=predicate.field,
                operator=predicate.operator,
                value=EvidenceOperand.from_dict(predicate.value),
            )

        return predicate

    def to_dict(self) -> dict[str, Any]:
        """
        Serialize the predicate using its original
        declarative representation.
        """
        result = asdict(self)

        if isinstance(self.value, EvidenceOperand):
            result["value"] = self.value.to_dict()

        return result


# Supported operators and compatible normalized field types.
#
# This catalog is also intended for declarative configuration
# validation and future Constructor metadata discovery.

PREDICATE_OPERATORS: dict[str, tuple[type, ...]] = {
    "equals": (str, int, Decimal),
    "not_equals": (str, int, Decimal),
    "contains": (str,),
    "in": (str, int, Decimal),
    "exists": (str, int, Decimal),
    "matches": (str,),
    "greater_than": (int, Decimal),
    "greater_or_equal": (int, Decimal),
    "less_than": (int, Decimal),
    "less_or_equal": (int, Decimal),
}


DYNAMIC_PREDICATE_OPERATORS = frozenset(
    {
        "equals",
        "not_equals",
        "contains",
        "greater_than",
        "greater_or_equal",
        "less_than",
        "less_or_equal",
    }
)


_COMPARISON_OPERATORS = {
    "equals": operator.eq,
    "not_equals": operator.ne,
    "greater_than": operator.gt,
    "greater_or_equal": operator.ge,
    "less_than": operator.lt,
    "less_or_equal": operator.le,
}


def _normalize_operand(
    value: Any,
    field_type: type,
) -> PacketFieldValue:
    """
    Normalize a predicate operand to the corresponding
    packet field type.

    Unlike captured field extraction, invalid operands
    represent configuration errors and raise ValueError.
    """
    if value is None or isinstance(value, bool):
        raise ValueError(f"Invalid predicate operand: {value!r}")

    if field_type is str:
        if isinstance(value, str):
            return value

        raise ValueError(f"Expected string operand, got {value!r}")

    if field_type is int:
        if isinstance(value, int):
            return value

        if isinstance(value, str):
            text = value.strip()

            try:
                if text.lower().startswith("0x"):
                    return int(text, 16)

                return int(text)
            except ValueError:
                pass

        raise ValueError(f"Expected integer operand, got {value!r}")

    if field_type is Decimal:
        if isinstance(value, (str, int, float, Decimal)):
            try:
                result = Decimal(str(value))

                if result.is_finite():
                    return result

            except (InvalidOperation, ValueError):
                pass

        raise ValueError(f"Expected finite decimal operand, got {value!r}")

    raise ValueError(f"Unsupported predicate field type: {field_type}")


def _validate_field_and_operator(
    predicate: PacketPredicate,
) -> type:
    """
    Validate the field identifier and operator.

    Shared by configuration validation and runtime
    preparation.
    """
    field = predicate.field
    operation = predicate.operator

    if not isinstance(field, str) or field not in PACKET_FIELDS:
        raise ValueError(f"Unsupported packet field '{field}'")

    if not isinstance(operation, str) or operation not in PREDICATE_OPERATORS:
        raise ValueError(f"Unsupported predicate operator '{operation}'")

    field_type = PACKET_FIELDS[field]

    if field_type not in PREDICATE_OPERATORS[operation]:
        raise ValueError(
            f"Operator '{operation}' is not supported " f"for field '{field}'"
        )

    return field_type


def prepare_predicate(
    predicate: PacketPredicate,
) -> Callable[[Any], bool]:
    """
    Validate and prepare a resolved packet predicate.

    Operand normalization and regular expression compilation
    are performed once, before packet evaluation begins.

    Unresolved dynamic operands are rejected.
    """
    field = predicate.field
    operation = predicate.operator
    value = predicate.value

    field_type = _validate_field_and_operator(predicate)

    if isinstance(value, EvidenceOperand):
        raise ValueError(f"Unresolved dynamic operand for field '{field}'")

    if not isinstance(field, str) or field not in PACKET_FIELDS:
        raise ValueError(f"Unsupported packet field '{field}'")

    if not isinstance(operation, str) or operation not in PREDICATE_OPERATORS:
        raise ValueError(f"Unsupported predicate operator '{operation}'")

    field_type = PACKET_FIELDS[field]

    if field_type not in PREDICATE_OPERATORS[operation]:
        raise ValueError(
            f"Operator '{operation}' is not supported " f"for field '{field}'"
        )

    # Field existence is evaluated independently from
    # ordinary value comparisons.
    if operation == "exists":
        if value is not None and not isinstance(value, bool):
            raise ValueError(
                "The 'exists' operator requires " "a Boolean operand or no operand"
            )

        expected = True if value is None else value

        return lambda packet: (
            (get_packet_field(packet, field) is not None) == expected
        )

    if operation == "in":
        if not isinstance(value, (list, tuple)) or not value:
            raise ValueError(
                "The 'in' operator requires " "a non-empty list of operands"
            )

        allowed_values = frozenset(
            _normalize_operand(item, field_type) for item in value
        )

        def matches_collection(packet: Any) -> bool:
            actual = get_packet_field(packet, field)

            return actual is not None and actual in allowed_values

        return matches_collection

    if operation == "matches":
        pattern = _normalize_operand(value, str)

        try:
            compiled_pattern = re.compile(str(pattern))
        except re.error as exc:
            raise ValueError(
                f"Invalid regular expression for " f"field '{field}': {pattern!r}"
            ) from exc

        def matches_pattern(packet: Any) -> bool:
            actual = get_packet_field(packet, field)

            return (
                isinstance(actual, str) and compiled_pattern.search(actual) is not None
            )

        return matches_pattern

    expected_value = _normalize_operand(
        value,
        field_type,
    )

    if operation == "contains":

        def matches_substring(packet: Any) -> bool:
            actual = get_packet_field(packet, field)

            return isinstance(actual, str) and str(expected_value) in actual

        return matches_substring

    comparison = _COMPARISON_OPERATORS[operation]

    def matches_comparison(packet: Any) -> bool:
        actual = get_packet_field(packet, field)

        if actual is None:
            return False

        return comparison(actual, expected_value)

    return matches_comparison


def validate_predicate(
    predicate: PacketPredicate,
) -> None:
    """
    Validate a static or dynamic predicate definition.

    Static predicates are validated using the same
    preparation logic as runtime filtering.

    Dynamic predicates are validated without resolving
    referenced evidence.
    """
    if not isinstance(predicate.value, EvidenceOperand):
        prepare_predicate(predicate)
        return

    target_type = _validate_field_and_operator(predicate)

    if predicate.operator not in DYNAMIC_PREDICATE_OPERATORS:
        raise ValueError(
            f"Operator '{predicate.operator}' does not "
            "support dynamic scalar operands"
        )

    source_field = predicate.value.packet_field
    source_type = PACKET_FIELDS[source_field]

    if target_type is not source_type:
        raise ValueError(
            f"Incompatible dynamic operand types: "
            f"field '{predicate.field}' requires "
            f"{target_type.__name__}, but source field "
            f"'{source_field}' provides "
            f"{source_type.__name__}"
        )
