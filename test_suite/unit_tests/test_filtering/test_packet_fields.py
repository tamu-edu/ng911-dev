from decimal import Decimal
from types import SimpleNamespace

import pytest

from services.messages.packet_fields import (
    PACKET_FIELDS,
    get_packet_field,
)


@pytest.fixture
def packet():
    return SimpleNamespace(
        number="42",
        sniff_timestamp="1796464800.123456789",
        ip=SimpleNamespace(
            src="10.0.0.1",
            dst="10.0.0.2",
        ),
        tcp=SimpleNamespace(
            srcport="5060",
            dstport="5061",
            stream="7",
        ),
        sip=SimpleNamespace(
            call_id="call-a@example.org",
            method="INVITE",
            cseq="123 INVITE",
            cseq_method="INVITE",
            via_branch="z9hG4bK-123",
            from_tag="from-a",
            to_tag="to-b",
            status_code="200",
            event="presence",
        ),
    )


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("packet.number", 42),
        (
            "packet.timestamp",
            Decimal("1796464800.123456789"),
        ),
        ("ip.src", "10.0.0.1"),
        ("ip.dst", "10.0.0.2"),
        ("tcp.srcport", 5060),
        ("tcp.dstport", 5061),
        ("tcp.stream", 7),
        ("sip.call_id", "call-a@example.org"),
        ("sip.method", "INVITE"),
        ("sip.cseq", 123),
        ("sip.cseq_method", "INVITE"),
        ("sip.via_branch", "z9hG4bK-123"),
        ("sip.from_tag", "from-a"),
        ("sip.to_tag", "to-b"),
        ("sip.status_code", 200),
        ("sip.event", "presence"),
    ],
)
def test_packet_field_extraction(packet, field, expected):
    result = get_packet_field(packet, field)

    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("http.request_method", "POST"),
        ("http.request_uri", "/lost"),
        (
            "http.request_full_uri",
            "https://example.org/lost",
        ),
        ("http.response_code", 200),
        ("http.request_in", 10),
        ("http.response_in", 12),
    ],
)
def test_http_field_extraction(field, expected):
    packet = SimpleNamespace(
        http=SimpleNamespace(
            request_method="POST",
            request_uri="/lost",
            request_full_uri="https://example.org/lost",
            response_code="200",
            request_in="10",
            response_in="12",
        )
    )

    assert get_packet_field(packet, field) == expected


def test_http_json_layer_fallback():
    packet = SimpleNamespace(
        **{
            "HTTP/JSON": SimpleNamespace(
                request_method="POST",
            )
        }
    )

    assert (
        get_packet_field(
            packet,
            "http.request_method",
        )
        == "POST"
    )


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("udp.srcport", 4000),
        ("udp.dstport", 4002),
        ("rtp.ssrc", 305419896),
        ("rtp.seq", 65535),
        ("rtp.timestamp", 16000),
        ("rtp.p_type", 0),
    ],
)
def test_media_field_extraction(field, expected):
    packet = SimpleNamespace(
        udp=SimpleNamespace(
            srcport="4000",
            dstport="4002",
        ),
        rtp=SimpleNamespace(
            ssrc="0x12345678",
            seq="65535",
            timestamp="16000",
            p_type="0",
        ),
    )

    assert get_packet_field(packet, field) == expected


def test_missing_layer(packet):
    assert (
        get_packet_field(
            packet,
            "rtp.ssrc",
        )
        is None
    )


def test_missing_field(packet):
    del packet.sip.call_id

    assert (
        get_packet_field(
            packet,
            "sip.call_id",
        )
        is None
    )


def test_missing_packet():
    assert (
        get_packet_field(
            None,
            "sip.call_id",
        )
        is None
    )


def test_empty_field(packet):
    packet.sip.call_id = ""

    assert (
        get_packet_field(
            packet,
            "sip.call_id",
        )
        is None
    )


def test_invalid_numeric_field(packet):
    packet.tcp.stream = "invalid"

    assert (
        get_packet_field(
            packet,
            "tcp.stream",
        )
        is None
    )


def test_invalid_timestamp(packet):
    packet.sniff_timestamp = "invalid"

    assert (
        get_packet_field(
            packet,
            "packet.timestamp",
        )
        is None
    )


@pytest.mark.parametrize(
    "timestamp",
    ["NaN", "Infinity", "-Infinity"],
)
def test_nonfinite_timestamp(packet, timestamp):
    packet.sniff_timestamp = timestamp

    assert (
        get_packet_field(
            packet,
            "packet.timestamp",
        )
        is None
    )


def test_timestamp_fallback():
    packet = SimpleNamespace(
        frame_info=SimpleNamespace(
            time_epoch="123.456789",
        )
    )

    assert get_packet_field(
        packet,
        "packet.timestamp",
    ) == Decimal("123.456789")


def test_layer_get_fallback():
    packet = SimpleNamespace(sip={"call_id": "call-a"})

    assert (
        get_packet_field(
            packet,
            "sip.call_id",
        )
        == "call-a"
    )


@pytest.mark.parametrize(
    "field",
    [
        "unknown.field",
        "sip.unknown",
        "packet.__dict__",
        "sip.__class__",
    ],
)
def test_unsupported_field(packet, field):
    with pytest.raises(
        ValueError,
        match="Unsupported packet field",
    ):
        get_packet_field(packet, field)


def test_packet_field_catalog():
    assert PACKET_FIELDS["sip.call_id"] is str
    assert PACKET_FIELDS["sip.cseq"] is int
    assert PACKET_FIELDS["packet.timestamp"] is Decimal


def test_extraction_does_not_modify_packet(packet):
    get_packet_field(packet, "sip.cseq")
    get_packet_field(packet, "packet.timestamp")

    assert packet.sip.cseq == "123 INVITE"

    assert packet.sniff_timestamp == "1796464800.123456789"
