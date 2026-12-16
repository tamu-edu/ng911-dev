import re
import warnings
from typing import Any
from dataclasses import replace
import logging

from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_predicates import (
    PacketPredicate,
    validate_predicate,
)
from services.config.types.lab_config import LabConfig
from services.config.types.test_description import (
    EvidenceFilter,
    VariationReference,
)
from services.message_collector_service import MessageCollectorService
from services.pcap_service import PcapCaptureService

_logger = logging.getLogger("LoggerService")


class EvidenceResolutionError(ValueError):
    """Invalid evidence configuration or unavailable evidence source."""


class DeclarativeEvidenceService:
    """
    Resolves named evidence from TestDescription using MessageCollectorService.

    Each instance is associated with one variation and one PCAP capture.

    Responsibilities:
        - Resolve evidence identifiers
        - Collect packets by logical interfaces
        - Filter SIP/HTTP messages using declarative predicates
        - Support logical I/O traffic direction
        - Cache resolved evidence

    This service does not execute checks or calculate verdicts.
    """

    def __init__(
        self,
        pcap_service: PcapCaptureService,
        lab_config: LabConfig,
        variation: VariationReference,
    ) -> None:
        self.pcap = pcap_service
        self.lab_config = lab_config

        self._evidence: dict[str, EvidenceFilter] = {
            item.id: item for item in variation.filtering_options
        }

        self._collectors: dict[tuple[str, ...], MessageCollectorService] = {}

        self._cache: dict[str, list[Any]] = {}
        self._resolution_stack: list[str] = []
        self._variation_name = variation.name

    def _log_resolution(
        self,
        evidence_id: str,
        event: str,
        details: str,
    ) -> None:
        """
        Emit contextual evidence resolution diagnostics.

        Diagnostics describe resolution behavior without
        exposing captured protocol values or payloads.
        """
        _logger.debug(
            "[EvidenceResolution][%s] " "variation=%s evidence=%s %s",
            event,
            self._variation_name,
            evidence_id,
            details,
        )

    @staticmethod
    def _field(layer: Any, *names: str) -> str:
        if layer is None:
            return ""

        for name in names:
            value = getattr(layer, name, None)

            if value is None:
                getter = getattr(layer, "get", None)

                if callable(getter):
                    value = getter(name)

            if value is not None and str(value) != "":
                return str(value)

        return ""

    @staticmethod
    def _protocol(evidence: EvidenceFilter) -> str | list[str]:
        if isinstance(evidence.packet_type, list):
            if not evidence.packet_type or any(
                not isinstance(item, str)
                or item.upper() not in {"SIP", "HTTP", "RTP", "UDP"}
                for item in evidence.packet_type
            ):
                raise EvidenceResolutionError(
                    f"Evidence '{evidence.id}' has invalid packet types"
                )

            protocols = [item.upper() for item in evidence.packet_type]

            if len(protocols) != len(set(protocols)):
                raise EvidenceResolutionError(
                    f"Evidence '{evidence.id}' has duplicate packet types"
                )

            if any(
                (
                    evidence.sip_method,
                    evidence.sip_response_method,
                    evidence.http_request_method,
                    evidence.response_status_code,
                    evidence.header_contains,
                    evidence.body_contains,
                )
            ):
                raise EvidenceResolutionError(
                    f"Evidence '{evidence.id}' cannot combine "
                    "multiple packet types with legacy protocol selectors"
                )

            return protocols

        explicit = evidence.packet_type.upper() if evidence.packet_type else ""

        sip = bool(evidence.sip_method or evidence.sip_response_method)

        http = bool(evidence.http_request_method)

        if sip and http:
            raise EvidenceResolutionError(
                f"Evidence '{evidence.id}' mixes SIP and HTTP predicates"
            )

        if evidence.sip_method and evidence.sip_response_method:
            raise EvidenceResolutionError(
                f"Evidence '{evidence.id}' mixes SIP requests and responses"
            )

        inferred = "SIP" if sip else "HTTP" if http else explicit

        if inferred not in {"SIP", "HTTP", "RTP", "UDP"}:
            raise EvidenceResolutionError(
                f"Evidence '{evidence.id}' requires " "SIP/HTTP/RTP/UDP packet type"
            )

        if explicit and explicit != inferred:
            raise EvidenceResolutionError(
                f"Evidence '{evidence.id}' has conflicting packet types"
            )

        if evidence.response_status_code and inferred not in {"SIP", "HTTP"}:
            raise EvidenceResolutionError(
                f"Evidence '{evidence.id}' cannot filter " f"status on {inferred}"
            )

        return inferred

    @staticmethod
    def _layer(packet: Any, protocol: str) -> Any:
        if protocol == "HTTP":
            return getattr(packet, "http", None) or getattr(packet, "HTTP/JSON", None)

        return getattr(packet, protocol.lower(), None)

    @staticmethod
    def _decode_content(value: str) -> str:
        """
        Decode hexadecimal content sometimes exposed by TShark.
        """

        compact = value.replace(":", "").replace(" ", "")

        if compact and len(compact) % 2 == 0 and re.fullmatch(r"[0-9a-fA-F]+", compact):
            return bytes.fromhex(compact).decode(
                "utf-8",
                errors="replace",
            )

        return value

    @classmethod
    def _body_text(cls, packet: Any, layer: Any) -> str:
        candidates = (
            cls._field(
                layer,
                "file_data",
                "msg_body",
                "body",
            ),
            cls._field(
                getattr(packet, "data", None),
                "data",
            ),
            cls._field(
                getattr(packet, "xml", None),
                "xml",
                "file_data",
            ),
        )

        return "\n".join(cls._decode_content(item) for item in candidates if item)

    @classmethod
    def _matches(
        cls,
        packet: Any,
        evidence: EvidenceFilter,
        protocol: str,
    ) -> bool:

        layer = cls._layer(packet, protocol)

        if layer is None:
            return False

        if protocol == "SIP":
            status = cls._field(
                layer,
                "status_code",
                "Status_Code",
            )

            method = cls._field(
                layer,
                "method",
                "Method",
            )

            cseq_method = cls._field(
                layer,
                "cseq_method",
                "CSeq_method",
            )

            # SIP request selection
            if evidence.sip_method:
                if status or method.upper() != evidence.sip_method.upper():
                    return False

            # SIP response selection
            if evidence.sip_response_method:
                if (
                    not status
                    or cseq_method.upper() != evidence.sip_response_method.upper()
                ):
                    return False

        elif protocol == "HTTP":
            status = cls._field(
                layer,
                "response_code",
            )

            method = cls._field(
                layer,
                "request_method",
                "method",
            )

            if evidence.http_request_method:
                if status or method.upper() != evidence.http_request_method.upper():
                    return False

        else:
            status = ""

        # A status predicate without a request selector
        # selects a protocol response.
        request_selector = bool(evidence.sip_method or evidence.http_request_method)

        if evidence.response_status_code and not request_selector:
            if status != str(evidence.response_status_code):
                return False

        # Header filtering
        if evidence.header_contains:
            header_text = "\n".join(
                [
                    cls._field(
                        layer,
                        "request_line",
                        "status_line",
                        "request_uri",
                        "request_full_uri",
                        "r_uri",
                        "msg_hdr",
                    ),
                    str(layer),
                ]
            )

            if evidence.header_contains not in header_text:
                return False

        # Body filtering
        if evidence.body_contains:
            body_text = cls._body_text(packet, layer)

            if evidence.body_contains not in body_text:
                return False

        return True

    def _get_collector(
        self,
        interface: str,
        protocol: str | list[str],
    ) -> MessageCollectorService:
        """
        Return a collector for the specified protocol configuration.

        Protocol order is preserved because it can affect
        I/O conduit port resolution.
        """
        protocols = protocol if isinstance(protocol, list) else [protocol]

        key = tuple(protocols)

        if key not in self._collectors:
            self._collectors[key] = MessageCollectorService(
                interfaces=[interface],
                pcap_service=self.pcap,
                lab_config=self.lab_config,
                packet_type=list(protocols),
            )

        return self._collectors[key]

    def resolve(
        self,
        evidence_id: str,
    ) -> list[Any]:
        """
        Resolve named evidence, including its dependencies.

        Successfully resolved evidence is cached, including
        empty results.

        Circular dependencies are rejected at runtime,
        protecting callers that construct evidence definitions
        without configuration validation.

        Failed resolution is not cached.
        """
        if evidence_id in self._cache:
            return self._cache[evidence_id]

        if evidence_id not in self._evidence:
            raise EvidenceResolutionError(f"Unknown evidence ID: '{evidence_id}'")

        if evidence_id in self._resolution_stack:
            cycle_start = self._resolution_stack.index(evidence_id)

            cycle = self._resolution_stack[cycle_start:] + [evidence_id]

            raise EvidenceResolutionError(
                "Circular evidence dependency: " f"{' -> '.join(cycle)}"
            )

        self._resolution_stack.append(evidence_id)

        try:
            matches = self._resolve_uncached(evidence_id)

            self._cache[evidence_id] = matches

            self._log_resolution(
                evidence_id,
                "RESOLVED",
                f"matches={len(matches)}",
            )

            return matches

        finally:
            self._resolution_stack.pop()

    def _resolve_predicates(
        self,
        evidence: EvidenceFilter,
    ) -> list[PacketPredicate] | None:
        """
        Resolve dynamic predicate operands using referenced
        evidence.

        Returns:
            list[PacketPredicate]:
                Predicates containing only resolved operands.

            None:
                At least one required dynamic operand could
                not be extracted from captured evidence.

        The original evidence configuration is not modified.
        """
        resolved: list[PacketPredicate] = []

        # Validate every predicate before resolving dependencies.
        # Missing evidence must not hide invalid configuration.
        for index, predicate in enumerate(evidence.predicates):
            try:
                validate_predicate(predicate)

            except ValueError as exc:
                raise EvidenceResolutionError(
                    f"Invalid predicate for evidence "
                    f"'{evidence.id}' at index {index}: "
                    f"{exc}"
                ) from exc

        missing_operand = False

        for index, predicate in enumerate(evidence.predicates):
            operand = predicate.value

            if not isinstance(
                operand,
                EvidenceOperand,
            ):
                resolved.append(predicate)
                continue

            try:
                packets = self.resolve(operand.evidence_id)

            except EvidenceResolutionError as exc:
                raise EvidenceResolutionError(
                    f"Unable to resolve dependency "
                    f"'{operand.evidence_id}' for evidence "
                    f"'{evidence.id}' at predicate "
                    f"index {index}: {exc}"
                ) from exc

            if not packets:
                self._log_resolution(
                    evidence.id,
                    "EMPTY_DEPENDENCY",
                    (
                        f"predicate={index} "
                        f"source={operand.evidence_id} "
                        f"field={operand.packet_field}"
                    ),
                )

                missing_operand = True
                continue

            packet = operand.select_packet(packets)

            if packet is None:
                self._log_resolution(
                    evidence.id,
                    "SELECTION_UNAVAILABLE",
                    (
                        f"predicate={index} "
                        f"source={operand.evidence_id} "
                        f"selector={operand.select} "
                        f"index={operand.index} "
                        f"candidates={len(packets)}"
                    ),
                )

                missing_operand = True
                continue

            value = operand.extract_value(packet)

            if value is None:
                self._log_resolution(
                    evidence.id,
                    "OPERAND_UNAVAILABLE",
                    (
                        f"predicate={index} "
                        f"source={operand.evidence_id} "
                        f"field={operand.packet_field} "
                        f"selector={operand.select} "
                        f"index={operand.index}"
                    ),
                )

                missing_operand = True
                continue

            resolved.append(
                replace(
                    predicate,
                    value=value,
                )
            )

        if missing_operand:
            return None

        return resolved

    def _resolve_uncached(
        self,
        evidence_id: str,
    ) -> list[Any]:
        """
        Resolve named evidence and return matching packets.

        Returns:
            list[Any]: Matching packets, possibly empty.

        Raises:
            EvidenceResolutionError:
                Invalid definition or unavailable capture.
        """

        if getattr(self.pcap, "capture", None) is None:
            raise EvidenceResolutionError("PCAP capture is unavailable")

        evidence = self._evidence[evidence_id]
        protocol = self._protocol(evidence)

        src = evidence.src_interface
        dst = evidence.dst_interface

        interfaces = self.lab_config.get_interfaces_data()

        if src not in interfaces or dst not in interfaces:
            raise EvidenceResolutionError(
                f"Evidence '{evidence_id}' references "
                f"an unknown interface: {src} -> {dst}"
            )

        # MessageCollectorService expects reverse interface pairs.
        parts = src.split("_", 2)

        if len(parts) != 3 or parts[0] != "IF" or dst != f"IF_{parts[2]}_{parts[1]}":
            raise EvidenceResolutionError(
                f"Evidence '{evidence_id}' requires "
                f"a reverse interface pair: {src} -> {dst}"
            )

        # Existing TD definitions contain request methods
        # alongside response status codes.
        # Until TD is updated, do not silently apply the status
        # predicate to a request.
        if evidence.response_status_code and (
            evidence.sip_method or evidence.http_request_method
        ):
            warnings.warn(
                f"Evidence '{evidence_id}': "
                "response_status_code is not applied "
                "to a request. Define separate response "
                "evidence with sip_response_method and "
                "response_status_code.",
                UserWarning,
                stacklevel=2,
            )

        try:
            collector = self._get_collector(
                src,
                protocol,
            )

            if evidence.collection_mode == "directional":
                packets = collector.get_directional_packets(
                    src_interface=src,
                    dst_interface=dst,
                )

            elif evidence.collection_mode == "requests":
                packets = collector.get_requests(src)

            elif evidence.collection_mode == "responses":
                packets = collector.get_responses(dst)

            elif evidence.collection_mode == "all":
                packets = collector.get_all(src)

            else:
                raise EvidenceResolutionError(
                    f"Evidence '{evidence.id}' has unsupported "
                    f"collection mode '{evidence.collection_mode}'"
                )

        except (ValueError, IndexError) as exc:
            raise EvidenceResolutionError(
                f"Unable to collect evidence '{evidence_id}': {exc}"
            ) from exc

        if isinstance(protocol, list):
            matches = list(packets)
        else:
            matches = [
                packet
                for packet in packets
                if self._matches(
                    packet,
                    evidence,
                    protocol,
                )
            ]

        if not packets:
            self._log_resolution(
                evidence_id,
                "NO_CANDIDATES",
                (f"protocol={protocol} " f"direction={src}->{dst}"),
            )

        if packets and not matches:
            self._log_resolution(
                evidence_id,
                "NO_LEGACY_MATCHES",
                f"candidates={len(packets)}",
            )

        if evidence.predicates:
            predicates = self._resolve_predicates(evidence)

            if predicates is None:
                self._log_resolution(
                    evidence_id,
                    "UNRESOLVED_PREDICATES",
                    "Required dynamic operands unavailable",
                )

                return []

            candidate_count = len(matches)

            try:
                matches = collector.filter_packets(
                    matches,
                    predicates,
                )

            except ValueError as exc:
                raise EvidenceResolutionError(
                    f"Invalid predicates for evidence " f"'{evidence_id}': {exc}"
                ) from exc

            if candidate_count and not matches:
                self._log_resolution(
                    evidence_id,
                    "NO_PREDICATE_MATCHES",
                    (f"candidates={candidate_count} " f"predicates={len(predicates)}"),
                )

        return matches

    def resolve_all(self) -> dict[str, list[Any]]:
        return {
            evidence_id: self.resolve(evidence_id) for evidence_id in self._evidence
        }

    def clear_cache(self) -> None:
        self._cache.clear()

        for collector in self._collectors.values():
            collector.clear_cache()
