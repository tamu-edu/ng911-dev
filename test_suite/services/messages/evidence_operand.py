from dataclasses import dataclass
from typing import Any
from collections.abc import Sequence

from services.messages.packet_selection import (
    select_packet,
    validate_packet_selection,
)
from services.messages.packet_fields import (
    PACKET_FIELDS,
    PacketFieldValue,
    get_packet_field,
)


@dataclass(frozen=True)
class EvidenceOperand:
    """
    Reference to a packet field from another evidence definition.

    Represents an unresolved dynamic predicate operand.

    Does not resolve evidence dependencies, select packets,
    retrieve captured traffic, or evaluate predicates.

    Packet selection and evidence resolution are handled
    by the calling service.
    """

    evidence_id: str
    extract: str
    field: str

    select: str = "first"
    index: int | None = None

    def __post_init__(self) -> None:
        """
        Validate the operand independently of any
        captured evidence.
        """
        if not isinstance(self.evidence_id, str) or not self.evidence_id.strip():
            raise ValueError("Evidence operand requires nonempty " "'$evidence'")

        if not isinstance(self.extract, str) or self.extract not in {
            "sip_field",
            "packet_field",
        }:
            raise ValueError(
                f"Unsupported evidence operand " f"extraction '{self.extract}'"
            )

        if not isinstance(self.field, str) or not self.field.strip():
            raise ValueError("Evidence operand requires nonempty " "'field'")

        if self.packet_field not in PACKET_FIELDS:
            raise ValueError(f"Unsupported packet field " f"'{self.packet_field}'")

        validate_packet_selection(
            self.select,
            self.index,
        )

    @property
    def packet_field(self) -> str:
        """
        Return the canonical packet field identifier.
        """
        if self.extract == "sip_field":
            return f"sip.{self.field}"

        return self.field

    @classmethod
    def from_dict(
        cls,
        spec: dict[str, Any],
    ) -> "EvidenceOperand":
        """
        Parse a declarative evidence operand.

        Packet selection defaults to the first packet
        in existing evidence collection order.
        """
        if not isinstance(spec, dict):
            raise ValueError("Evidence operand must be a mapping")

        required_keys = {
            "$evidence",
            "extract",
            "field",
        }

        allowed_keys = required_keys | {
            "select",
            "index",
        }

        missing_keys = required_keys - spec.keys()
        unknown_keys = spec.keys() - allowed_keys

        if missing_keys:
            raise ValueError(
                "Evidence operand missing required keys: " f"{sorted(missing_keys)}"
            )

        if unknown_keys:
            raise ValueError(
                "Evidence operand contains unsupported keys: "
                f"{sorted(unknown_keys, key=str)}"
            )

        return cls(
            evidence_id=spec["$evidence"],
            extract=spec["extract"],
            field=spec["field"],
            select=spec.get("select", "first"),
            index=spec.get("index"),
        )

    def to_dict(self) -> dict[str, Any]:
        """
        Serialize the declarative binding.

        Default selection is omitted to preserve the
        existing representation of legacy bindings.
        """
        result: dict[str, Any] = {
            "$evidence": self.evidence_id,
            "extract": self.extract,
            "field": self.field,
        }

        if self.select != "first":
            result["select"] = self.select

        if self.index is not None:
            result["index"] = self.index

        return result

    def extract_value(
        self,
        packet: Any,
    ) -> PacketFieldValue | None:
        """
        Extract a normalized scalar from a selected packet.

        Missing packets and missing or malformed captured
        fields return None.

        A missing value must be handled by the caller
        before predicate evaluation.
        """
        return get_packet_field(
            packet,
            self.packet_field,
        )

    def select_packet(
        self,
        packets: Sequence[Any],
    ) -> Any | None:
        """
        Select a packet according to the configured
        selection strategy.
        """
        return select_packet(
            packets,
            selector=self.select,
            index=self.index,
        )

    def resolve_value(
        self,
        packets: Sequence[Any],
    ) -> PacketFieldValue | None:
        """
        Select a packet and extract its normalized value.

        Missing packets, unavailable selections, and
        missing or malformed fields return None.
        """
        packet = self.select_packet(packets)

        if packet is None:
            return None

        return self.extract_value(packet)
