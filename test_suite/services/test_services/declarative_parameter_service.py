from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

from services.aux_services.message_services import (
    get_header_field_value,
    extract_all_contents_from_message_body,
)
from services.aux_services.sip_services import extract_sip_header_values
from services.aux_services.sip_msg_body_services import clean_up_string
from services.config.types.lab_config import LabConfig
from services.test_services.declarative_evidence_service import (
    DeclarativeEvidenceService,
)
from services.messages.packet_fields import get_raw_field


class DeclarativeParameterService:
    """
    Resolves declarative parameter bindings into arguments
    accepted by existing TestSuite check functions.

    Supports:
        - Named evidence references
        - Packet selection
        - SIP field and header extraction
        - SIP Call-Info extraction
        - SIP message body extraction
        - Geolocation data
        - Logical interface FQDN/IP resolution
        - Entity certificate/key paths
        - LabConfig parts by dotted path (dictionary form)

    Does not execute checks or calculate verdicts.
    """

    def __init__(
        self,
        evidence_service: DeclarativeEvidenceService,
        lab_config: LabConfig,
    ) -> None:
        self.evidence = evidence_service
        self.lab_config = lab_config

    @staticmethod
    def _first(messages: list[Any]) -> Any | None:
        return messages[0] if messages else None

    def _resolve_evidence(
        self,
        spec: dict,
        allowed: set[str],
    ) -> Any:
        evidence_id = spec["$evidence"]

        if not isinstance(evidence_id, str) or evidence_id not in allowed:
            raise ValueError(
                f"Check parameter references undeclared evidence " f"'{evidence_id}'"
            )

        extract = spec.get("extract", "first")

        optional = spec.get("optional", False)

        if not isinstance(optional, bool):
            raise ValueError("Evidence binding 'optional' must be a boolean")

        allowed_keys = {"$evidence", "extract", "optional"}

        if extract == "sip_field":
            allowed_keys.add("field")

        elif extract == "sip_header":
            allowed_keys.add("header")

        elif extract == "sip_call_info":
            allowed_keys.add("purpose")

        unexpected = set(spec) - allowed_keys

        if unexpected:
            raise ValueError(
                f"Unexpected parameter binding fields: " f"{sorted(unexpected)}"
            )

        supported = {
            "packets",
            "count",
            "exists",
            "first",
            "packet",
            "sip_field",
            "sip_header",
            "sip_body",
            "sip_call_info",
            "geolocation_data",
        }

        if extract not in supported:
            raise ValueError(f"Unknown evidence extraction: '{extract}'")

        packets = self.evidence.resolve(evidence_id)

        # Entire evidence collection.
        if extract == "packets":
            return packets

        # Number of matching packets.
        if extract == "count":
            return len(packets)

        # Whether any matching packet exists.
        if extract == "exists":
            return bool(packets)

        packet = self._first(packets)

        # First matching packet.
        if extract in {"first", "packet"}:
            return packet

        if packet is None:
            if optional and extract == "geolocation_data":
                return SimpleNamespace(
                    geolocation=None,
                    message_body=None,
                )

            return None

        # SIP layer field.
        if extract == "sip_field":
            field = spec.get("field")

            if not isinstance(field, str) or not field.strip():
                raise ValueError("sip_field requires nonempty 'field'")

            sip = getattr(packet, "sip", None)

            return get_raw_field(sip, field)

        # SIP header value.
        if extract == "sip_header":
            header = spec.get("header")

            if not isinstance(header, str) or not header.strip():
                raise ValueError("sip_header requires nonempty 'header'")

            return clean_up_string(get_header_field_value(packet, header))

        # Parsed SIP message body.
        if extract == "sip_body":
            return extract_all_contents_from_message_body(packet)

        # SIP Call-Info parameter.
        if extract == "sip_call_info":
            purpose = spec.get("purpose")

            if not isinstance(purpose, str) or not purpose.strip():
                raise ValueError("sip_call_info requires nonempty 'purpose'")

            return clean_up_string(
                str(
                    extract_sip_header_values(
                        packet,
                        "Call-Info",
                        purpose,
                    )
                )
            )

        # Geolocation data expected by existing validators.
        if extract == "geolocation_data":
            return SimpleNamespace(
                geolocation=get_header_field_value(
                    packet,
                    "Geolocation",
                ),
                message_body=extract_all_contents_from_message_body(packet),
            )

        raise ValueError(f"Unknown evidence extraction: '{extract}'")

    def _resolve_interface(self, spec: dict) -> Any:
        allowed_keys = {"$interface", "field"}

        if set(spec) - allowed_keys:
            raise ValueError(
                "Interface binding accepts only '$interface' " "and optional 'field'"
            )

        interface_name = spec["$interface"]
        field = spec.get("field", "fqdn_or_ip")

        allowed_fields = {
            "fqdn",
            "ip",
            "fqdn_or_ip",
            "fqdn_and_ip",
        }

        if not isinstance(field, str) or field not in allowed_fields:
            raise ValueError(f"Unsupported interface field '{field}'")

        interfaces = self.lab_config.get_interfaces_data()
        interface = interfaces.get(interface_name)

        if interface is None:
            raise ValueError(f"Unknown interface '{interface_name}'")

        if field == "fqdn_and_ip":
            return [
                value
                for value in (
                    interface.get("fqdn"),
                    interface.get("ip"),
                )
                if value
            ] or None

        if field == "fqdn_or_ip":
            return interface.get("fqdn") or interface.get("ip")

        return interface.get(field)

    def _resolve_entity(self, spec: dict) -> Any:
        """
        Resolves an entity certificate/key path from LabConfig.

        Binding:
            $entity: "<entity name>"
            field: "certificate_file" | "certificate_key"
            optional: true | false   (default: false)

        With optional: true an unconfigured (empty) path resolves to None
        instead of raising, so the validator decides whether it is needed
        (e.g. an unsigned JWS does not need certificate/key files).
        Unknown entity or unsupported field always raise.
        """
        required_keys = {"$entity", "field"}
        allowed_keys = required_keys | {"optional"}

        if not required_keys <= set(spec) or set(spec) - allowed_keys:
            raise ValueError(
                "Entity binding requires '$entity' and 'field' "
                "(and optionally 'optional')"
            )

        entity_name = spec["$entity"]
        field_name = spec["field"]
        optional = spec.get("optional", False)

        if not isinstance(optional, bool):
            raise ValueError("Entity binding 'optional' must be a boolean")

        allowed_fields = {"certificate_file", "certificate_key"}

        if field_name not in allowed_fields:
            raise ValueError(f"Unsupported entity field '{field_name}'")

        entity = next(
            (item for item in self.lab_config.entities if item.name == entity_name),
            None,
        )

        if entity is None:
            raise ValueError(f"Unknown entity '{entity_name}'")

        value = getattr(entity, field_name)

        if not value:
            if optional:
                return None
            raise ValueError(f"Entity '{entity_name}' has no configured '{field_name}'")

        return value

    def _resolve(
        self,
        value: Any,
        allowed: set[str],
    ) -> Any:
        if isinstance(value, Mapping):

            if "$evidence" in value:
                return self._resolve_evidence(
                    dict(value),
                    allowed,
                )

            if "$interface" in value:
                return self._resolve_interface(dict(value))

            if "$entity" in value:
                return self._resolve_entity(dict(value))

            return {key: self._resolve(item, allowed) for key, item in value.items()}

        if isinstance(value, list):
            return [self._resolve(item, allowed) for item in value]

        return value

    def prepare(
        self,
        parameters: dict[str, Any],
        evidence_ids: list[str],
    ) -> dict[str, Any]:
        """
        Prepare parameters for an existing check function.

        Only evidence IDs declared by the check may be referenced.
        """

        allowed = set(evidence_ids)

        return {key: self._resolve(value, allowed) for key, value in parameters.items()}
