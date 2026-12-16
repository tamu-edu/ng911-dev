def get_first_packet(packets: list):
    """Return the first packet without converting it to a string."""
    return packets[0] if packets else None


def get_sip_call_id(packet) -> str | None:
    """Extract the Call-ID using the legacy SIP message parser."""
    if packet is None:
        return None

    from services.messages.sip.sip_message import SipMessage

    return SipMessage.from_packet(packet).call_id


def get_http_body(packet) -> str | None:
    """Extract the HTTP body using the legacy HTTP message parser."""
    if packet is None:
        return None

    from services.messages.http.http_message import HttpMessage

    return HttpMessage.from_packet(packet).body


def sum_packet_lengths(packets: list) -> int:
    """
    Return the sum of the lengths of the supplied packets.

    This is distinct from counting packets.
    """
    return sum(len(packet) for packet in packets)
