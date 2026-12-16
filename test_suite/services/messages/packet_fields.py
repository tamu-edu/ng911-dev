from decimal import Decimal, InvalidOperation
from typing import Any

PacketFieldValue = str | int | Decimal


# Public field catalog.
#
# Defines supported packet field identifiers and their
# normalized value types.
#
# Consumed by packet filtering, evidence extraction,
# and future declarative configuration validation.

PACKET_FIELDS: dict[str, type] = {
    # Capture metadata
    "packet.number": int,
    "packet.timestamp": Decimal,
    # Observed network coordinates
    "ip.src": str,
    "ip.dst": str,
    # TCP
    "tcp.srcport": int,
    "tcp.dstport": int,
    "tcp.stream": int,
    # UDP
    "udp.srcport": int,
    "udp.dstport": int,
    # SIP
    "sip.call_id": str,
    "sip.method": str,
    "sip.cseq": int,
    "sip.cseq_method": str,
    "sip.via_branch": str,
    "sip.from_tag": str,
    "sip.to_tag": str,
    "sip.status_code": int,
    "sip.event": str,
    # HTTP
    "http.request_method": str,
    "http.request_uri": str,
    "http.request_full_uri": str,
    "http.response_code": int,
    "http.request_in": int,
    "http.response_in": int,
    # RTP
    "rtp.ssrc": int,
    "rtp.seq": int,
    "rtp.timestamp": int,
    "rtp.p_type": int,
}


def get_raw_field(
    source: Any,
    name: str,
) -> Any:
    """
    Retrieve a raw field from a packet or protocol layer.

    Supports attribute-based access and the optional
    get() interface exposed by packet layers.

    Preserves the original field value without
    normalization or type conversion.
    """
    if source is None:
        return None

    value = getattr(source, name, None)

    if value is None:
        getter = getattr(source, "get", None)

        if callable(getter):
            value = getter(name)

    return value


def _get_layer(
    packet: Any,
    protocol: str,
) -> Any:
    """
    Retrieve a supported protocol layer.

    HTTP/JSON is accepted as an alternative HTTP layer,
    consistently with existing declarative filtering.
    """
    layer = getattr(packet, protocol, None)

    if layer is None and protocol == "http":
        layer = getattr(packet, "HTTP/JSON", None)

    return layer


def _normalize_value(
    value: Any,
    value_type: type,
) -> PacketFieldValue | None:
    """
    Convert a captured field into its declared value type.

    Missing, malformed, or non-finite values resolve to None.
    """
    if value is None:
        return None

    text = str(value)

    if not text.strip():
        return None

    if value_type is str:
        return text

    text = text.strip()

    try:
        if value_type is int:
            if text.lower().startswith("0x"):
                return int(text, 16)

            return int(text)

        if value_type is Decimal:
            result = Decimal(text)

            return result if result.is_finite() else None

    except (ValueError, TypeError, InvalidOperation):
        return None

    raise ValueError(f"Unsupported packet field type: {value_type}")


def get_packet_field(
    packet: Any,
    field: str,
) -> PacketFieldValue | None:
    """
    Extract a normalized value from a captured packet.

    Only fields registered in PACKET_FIELDS are supported.

    Unsupported field identifiers raise ValueError.
    Missing or malformed captured values return None.

    Network and transport fields represent observed
    physical packet coordinates, not logical endpoints.

    This function does not perform packet retrieval,
    filtering, evidence resolution, or verdict generation.
    """
    if field not in PACKET_FIELDS:
        raise ValueError(f"Unsupported packet field '{field}'")

    if packet is None:
        return None

    protocol, name = field.split(".", 1)

    # Capture-level fields.
    if protocol == "packet":
        if name == "timestamp":
            value = get_raw_field(
                packet,
                "sniff_timestamp",
            )

            if value is None:
                value = get_raw_field(
                    getattr(packet, "frame_info", None),
                    "time_epoch",
                )
        else:
            value = get_raw_field(packet, name)

    # Protocol-specific fields.
    else:
        layer = _get_layer(packet, protocol)

        value = get_raw_field(layer, name)

        # SIP CSeq may contain both sequence and method:
        # "123 INVITE".
        #
        # The public sip.cseq identifier represents
        # the numeric sequence component.
        if field == "sip.cseq" and value is not None:
            parts = str(value).split()

            value = parts[0] if parts else None

    return _normalize_value(
        value,
        PACKET_FIELDS[field],
    )
