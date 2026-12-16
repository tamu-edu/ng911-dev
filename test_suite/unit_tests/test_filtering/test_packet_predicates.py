from decimal import Decimal
from types import SimpleNamespace

import pytest

from services.message_collector_service import MessageCollectorService
from services.messages.packet_predicates import PacketPredicate


@pytest.fixture
def packets():
    return [
        SimpleNamespace(
            number="1",
            sniff_timestamp="100.000000001",
            sip=SimpleNamespace(
                call_id="call-a",
                method="INVITE",
                cseq="10 INVITE",
            ),
        ),
        SimpleNamespace(
            number="2",
            sniff_timestamp="100.000000002",
            sip=SimpleNamespace(
                call_id="call-a",
                status_code="200",
                cseq="10 INVITE",
            ),
        ),
        SimpleNamespace(
            number="3",
            sniff_timestamp="101.0",
            sip=SimpleNamespace(
                call_id="call-b",
                method="BYE",
                cseq="11 BYE",
            ),
        ),
        SimpleNamespace(
            number="4",
            sniff_timestamp="102.0",
            http=SimpleNamespace(
                request_method="POST",
                request_uri="/lost",
            ),
        ),
    ]


def frame_numbers(packets):
    return [int(packet.number) for packet in packets]


@pytest.mark.parametrize(
    ("field", "operator", "value", "expected"),
    [
        ("sip.call_id", "equals", "call-a", [1, 2]),
        ("sip.call_id", "not_equals", "call-a", [3]),
        ("sip.call_id", "contains", "call-", [1, 2, 3]),
        ("sip.method", "equals", "INVITE", [1]),
        ("sip.method", "equals", "invite", []),
        ("sip.method", "in", ["INVITE", "BYE"], [1, 3]),
        ("sip.status_code", "equals", 200, [2]),
        ("sip.status_code", "equals", "200", [2]),
        ("sip.cseq", "equals", 10, [1, 2]),
        ("sip.cseq", "not_equals", 10, [3]),
        ("sip.cseq", "greater_than", 10, [3]),
        ("sip.cseq", "greater_or_equal", 10, [1, 2, 3]),
        ("sip.cseq", "less_than", 11, [1, 2]),
        ("sip.cseq", "less_or_equal", 10, [1, 2]),
        ("sip.cseq", "in", [10, "11"], [1, 2, 3]),
        ("sip.call_id", "matches", r"^call-a$", [1, 2]),
        ("sip.call_id", "matches", r"call-[ab]", [1, 2, 3]),
        ("sip.call_id", "exists", None, [1, 2, 3]),
        ("sip.call_id", "exists", True, [1, 2, 3]),
        ("sip.call_id", "exists", False, [4]),
        ("sip.status_code", "exists", None, [2]),
        ("http.request_uri", "contains", "/lost", [4]),
        ("packet.number", "greater_than", 2, [3, 4]),
        (
            "packet.timestamp",
            "greater_than",
            "100.000000001",
            [2, 3, 4],
        ),
        (
            "packet.timestamp",
            "equals",
            Decimal("100.000000002"),
            [2],
        ),
        (
            "packet.timestamp",
            "less_than",
            "100.000000002",
            [1],
        ),
    ],
)
def test_packet_predicate(
    packets,
    field,
    operator,
    value,
    expected,
):
    result = MessageCollectorService.filter_packets(
        packets,
        [
            PacketPredicate(
                field=field,
                operator=operator,
                value=value,
            )
        ],
    )

    assert frame_numbers(result) == expected


def test_multiple_predicates(packets):
    result = MessageCollectorService.filter_packets(
        packets,
        [
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            ),
            PacketPredicate(
                field="sip.status_code",
                operator="equals",
                value=200,
            ),
        ],
    )

    assert frame_numbers(result) == [2]


def test_empty_predicates(packets):
    result = MessageCollectorService.filter_packets(
        packets,
        [],
    )

    assert result == packets


def test_empty_packet_collection():
    result = MessageCollectorService.filter_packets(
        [],
        [
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    assert result == []


def test_predicates_preserve_packet_order(packets):
    unordered = [
        packets[2],
        packets[0],
        packets[1],
    ]

    result = MessageCollectorService.filter_packets(
        unordered,
        [
            PacketPredicate(
                field="sip.call_id",
                operator="exists",
            )
        ],
    )

    assert frame_numbers(result) == [3, 1, 2]


def test_predicates_do_not_modify_collection(packets):
    original = list(packets)

    result = MessageCollectorService.filter_packets(
        packets,
        [
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    assert packets == original
    assert result[0] is packets[0]
    assert result[1] is packets[1]


@pytest.mark.parametrize(
    "operator",
    [
        "equals",
        "not_equals",
        "greater_than",
        "greater_or_equal",
        "less_than",
        "less_or_equal",
    ],
)
def test_missing_numeric_field(operator):
    packets = [
        SimpleNamespace(
            sip=SimpleNamespace(
                method="INVITE",
            )
        )
    ]

    result = MessageCollectorService.filter_packets(
        packets,
        [
            PacketPredicate(
                field="sip.status_code",
                operator=operator,
                value=200,
            )
        ],
    )

    assert result == []


def test_malformed_captured_value():
    packets = [
        SimpleNamespace(
            sip=SimpleNamespace(
                status_code="invalid",
            )
        )
    ]

    result = MessageCollectorService.filter_packets(
        packets,
        [
            PacketPredicate(
                field="sip.status_code",
                operator="greater_than",
                value=100,
            )
        ],
    )

    assert result == []


@pytest.mark.parametrize(
    ("field", "operator", "value"),
    [
        ("unknown.field", "equals", "value"),
        ("sip.call_id", "unknown_operator", "value"),
        ("sip.call_id", "greater_than", "call-a"),
        ("sip.cseq", "contains", "10"),
        ("sip.cseq", "matches", r"\d+"),
        ("sip.cseq", "equals", "invalid"),
        ("sip.cseq", "equals", 10.5),
        ("sip.cseq", "equals", True),
        ("sip.call_id", "equals", 123),
        ("sip.call_id", "equals", None),
        ("sip.call_id", "matches", "[invalid"),
        ("sip.call_id", "in", "call-a"),
        ("sip.call_id", "in", []),
        ("sip.call_id", "in", ["call-a", 1]),
        ("sip.call_id", "exists", "true"),
        ("packet.timestamp", "equals", "NaN"),
        ("packet.timestamp", "equals", "Infinity"),
    ],
)
def test_invalid_predicates(field, operator, value):
    # Invalid configuration must be rejected even
    # when no captured packets are available.
    with pytest.raises(ValueError):
        MessageCollectorService.filter_packets(
            [],
            [
                PacketPredicate(
                    field=field,
                    operator=operator,
                    value=value,
                )
            ],
        )


def test_invalid_predicate_after_nonmatching_predicate(packets):
    with pytest.raises(ValueError):
        MessageCollectorService.filter_packets(
            packets,
            [
                PacketPredicate(
                    field="sip.call_id",
                    operator="equals",
                    value="nonexistent-call",
                ),
                PacketPredicate(
                    field="unknown.field",
                    operator="equals",
                    value="value",
                ),
            ],
        )
