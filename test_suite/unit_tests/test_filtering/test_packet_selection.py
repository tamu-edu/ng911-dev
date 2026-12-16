from decimal import Decimal
from types import SimpleNamespace

import pytest

from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_selection import select_packet


@pytest.fixture
def packets():
    # Deliberately not in chronological order.
    return [
        SimpleNamespace(
            number="5",
            sniff_timestamp="105.000000001",
            sip=SimpleNamespace(call_id="call-c"),
        ),
        SimpleNamespace(
            number="2",
            sniff_timestamp="102.000000001",
            sip=SimpleNamespace(call_id="call-a"),
        ),
        SimpleNamespace(
            number="3",
            sniff_timestamp="103.000000001",
            sip=SimpleNamespace(call_id="call-b"),
        ),
    ]


# ---------------------------------------------------------
# Packet selection
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("selector", "index", "expected"),
    [
        ("first", None, "5"),
        ("last", None, "3"),
        ("earliest", None, "2"),
        ("latest", None, "5"),
        ("index", 0, "5"),
        ("index", 1, "2"),
        ("index", 2, "3"),
    ],
)
def test_packet_selection(
    packets,
    selector,
    index,
    expected,
):
    result = select_packet(
        packets,
        selector=selector,
        index=index,
    )

    assert result.number == expected


def test_default_packet_selection(packets):
    assert select_packet(packets) is packets[0]


@pytest.mark.parametrize(
    ("selector", "index"),
    [
        ("first", None),
        ("last", None),
        ("earliest", None),
        ("latest", None),
        ("index", 0),
    ],
)
def test_empty_packet_selection(selector, index):
    assert (
        select_packet(
            [],
            selector=selector,
            index=index,
        )
        is None
    )


def test_packet_selection_out_of_range(packets):
    assert (
        select_packet(
            packets,
            selector="index",
            index=99,
        )
        is None
    )


def test_packet_selection_preserves_order(packets):
    original = list(packets)

    select_packet(
        packets,
        selector="earliest",
    )

    select_packet(
        packets,
        selector="latest",
    )

    assert packets == original

    assert [packet.number for packet in packets] == ["5", "2", "3"]


@pytest.mark.parametrize(
    "selector",
    ["earliest", "latest"],
)
def test_chronological_selection_equal_timestamps(selector):
    first = SimpleNamespace(
        number="5",
        sniff_timestamp="100.0",
    )

    second = SimpleNamespace(
        number="2",
        sniff_timestamp="100.0",
    )

    assert (
        select_packet(
            [first, second],
            selector=selector,
        )
        is first
    )


@pytest.mark.parametrize(
    "selector",
    ["earliest", "latest"],
)
def test_chronological_selection_missing_timestamps(selector):
    missing = SimpleNamespace(number="1")

    valid = SimpleNamespace(
        number="2",
        sniff_timestamp="100.0",
    )

    invalid = SimpleNamespace(
        number="3",
        sniff_timestamp="invalid",
    )

    assert (
        select_packet(
            [missing, valid, invalid],
            selector=selector,
        )
        is valid
    )


@pytest.mark.parametrize(
    "selector",
    ["earliest", "latest"],
)
def test_chronological_selection_no_valid_timestamps(selector):
    packets = [
        SimpleNamespace(number="1"),
        SimpleNamespace(sniff_timestamp="invalid"),
        SimpleNamespace(sniff_timestamp="NaN"),
    ]

    assert (
        select_packet(
            packets,
            selector=selector,
        )
        is None
    )


def test_chronological_selection_timestamp_precision():
    first = SimpleNamespace(
        sniff_timestamp="1796464800.123456789",
    )

    second = SimpleNamespace(
        sniff_timestamp="1796464800.123456788",
    )

    assert (
        select_packet(
            [first, second],
            selector="earliest",
        )
        is second
    )

    assert (
        select_packet(
            [first, second],
            selector="latest",
        )
        is first
    )


@pytest.mark.parametrize(
    ("selector", "index"),
    [
        ("unknown", None),
        ("index", None),
        ("index", -1),
        ("index", True),
        ("index", 1.5),
        ("index", "1"),
        ("first", 0),
        ("last", 0),
        ("earliest", 0),
        ("latest", 0),
        (None, None),
        ([], None),
    ],
)
def test_invalid_packet_selection(selector, index):
    # Invalid selection configuration must be rejected
    # even when there are no captured packets.
    with pytest.raises(ValueError):
        select_packet(
            [],
            selector=selector,
            index=index,
        )


# ---------------------------------------------------------
# Evidence operand integration
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("selector", "index", "expected"),
    [
        ("first", None, "call-c"),
        ("last", None, "call-b"),
        ("earliest", None, "call-a"),
        ("latest", None, "call-c"),
        ("index", 1, "call-a"),
    ],
)
def test_evidence_operand_selection(
    packets,
    selector,
    index,
    expected,
):
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
        select=selector,
        index=index,
    )

    assert operand.resolve_value(packets) == expected


def test_evidence_operand_temporal_value(packets):
    operand = EvidenceOperand(
        evidence_id="source",
        extract="packet_field",
        field="packet.timestamp",
        select="earliest",
    )

    assert operand.resolve_value(packets) == Decimal("102.000000001")


def test_evidence_operand_default_selection(packets):
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
    )

    assert operand.resolve_value(packets) == "call-c"


def test_evidence_operand_does_not_skip_missing_field():
    packets = [
        SimpleNamespace(
            sip=SimpleNamespace(),
        ),
        SimpleNamespace(
            sip=SimpleNamespace(
                call_id="call-a",
            ),
        ),
    ]

    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
    )

    assert operand.resolve_value(packets) is None


def test_evidence_operand_out_of_range(packets):
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
        select="index",
        index=99,
    )

    assert operand.resolve_value(packets) is None


def test_evidence_operand_empty_collection():
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
    )

    assert operand.resolve_value([]) is None


@pytest.mark.parametrize(
    ("selector", "index", "expected_number"),
    [
        ("first", None, "5"),
        ("last", None, "3"),
        ("earliest", None, "2"),
        ("latest", None, "5"),
        ("index", 1, "2"),
    ],
)
def test_evidence_operand_select_packet(
    packets,
    selector,
    index,
    expected_number,
):
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
        select=selector,
        index=index,
    )

    result = operand.select_packet(packets)

    assert result.number == expected_number

    assert operand.resolve_value(packets) == operand.extract_value(result)


def test_evidence_operand_select_packet_empty():
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
    )

    assert operand.select_packet([]) is None


def test_evidence_operand_select_packet_out_of_range(
    packets,
):
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
        select="index",
        index=99,
    )

    assert operand.select_packet(packets) is None
