import re
from typing import Any

from services.aux_services.message_services import (
    extract_all_contents_from_message_body,
    extract_json_data_from_http,
)


def get_http_request_uri(packet: Any) -> str:
    """Return the full HTTP request URI, falling back to request_uri."""
    if packet is None:
        return ""

    http = getattr(packet, "http", None)

    return (
        getattr(http, "request_full_uri", None)
        or getattr(http, "request_uri", None)
        or ""
    )


def get_http_response_code(packet: Any) -> Any:
    """Extract the HTTP response code without changing its representation."""
    if packet is None:
        return None

    return getattr(
        getattr(packet, "http", None),
        "response_code",
        None,
    )


def get_first_http_request(
    packets: list,
    method: str | None = None,
    uri_contains: str | None = None,
    after_packet: Any = None,
    require_after_packet: bool = False,
) -> Any:
    """
    Select the first matching HTTP request in collection order.

    When after_packet is supplied, only requests strictly after
    that packet's timestamp are eligible.

    If require_after_packet is True, an absent reference packet
    prevents selection.
    """
    if require_after_packet and after_packet is None:
        return None

    after_timestamp = (
        float(after_packet.sniff_timestamp) if after_packet is not None else None
    )

    for packet in packets or []:
        http = getattr(packet, "http", None)

        if http is None or not hasattr(http, "request_method"):
            continue

        if method and http.request_method != method:
            continue

        if uri_contains and uri_contains not in get_http_request_uri(packet):
            continue

        if (
            after_timestamp is not None
            and float(packet.sniff_timestamp) <= after_timestamp
        ):
            continue

        return packet

    return None


def get_first_http_response(
    packets: list,
    after_packet: Any = None,
) -> Any:
    """
    Select the first HTTP response in collection order.

    If the reference packet is absent, no timestamp restriction
    is applied. When the reference packet is an HTTP request, only a
    response to that exact request (``http.request_in``) is eligible, so a
    response to a different request is never taken as the answer to an
    unanswered one.
    """
    after_timestamp = (
        float(after_packet.sniff_timestamp) if after_packet is not None else None
    )
    request_frame = (
        str(after_packet.number)
        if after_packet is not None
        and hasattr(getattr(after_packet, "http", None), "request_method")
        else None
    )

    for packet in packets or []:
        http = getattr(packet, "http", None)

        if http is None or not hasattr(http, "response_code"):
            continue

        request_in = getattr(http, "request_in", None)
        if (
            request_frame is not None
            and request_in is not None
            and str(request_in) != request_frame
        ):
            continue

        if (
            after_timestamp is not None
            and float(packet.sniff_timestamp) <= after_timestamp
        ):
            continue

        return packet

    return None


def get_http_xml_body(packet: Any) -> str:
    """Extract the first XML content part from an HTTP message."""
    for body in extract_all_contents_from_message_body(packet):
        if "xml" in body["Content-Type"]:
            return body["body"]

    return ""


def get_http_json_body(packet: Any) -> Any:
    """Extract the parsed JSON body using the existing HTTP parser."""
    return extract_json_data_from_http(packet)


def get_http_uri_parameter(
    uri: str,
    parameter_name: str,
) -> str | None:
    """
    Extract a URI parameter value.

    Supports both '?' and '&' separators without changing
    or decoding the captured parameter value.
    """
    match = re.search(
        rf"{re.escape(parameter_name)}=([^&?]+)",
        uri or "",
    )

    return match.group(1) if match else None


def get_qualified_name_part(
    value: str | None,
    part: str,
) -> str | None:
    """Extract the local name or host from a name@host value."""
    if part not in {"name", "host"}:
        raise ValueError(f"Unsupported qualified name part: {part}")

    name, _, host = (value or "").partition("@")

    if part == "name":
        return name or None

    return host.lstrip("/") or None
