from decimal import Decimal
from types import SimpleNamespace

import pytest

from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_fields import get_raw_field
from services.test_services.declarative_parameter_service import (
    DeclarativeParameterService,
)


@pytest.fixture
def packet():
    return SimpleNamespace(
        number="42",
        sniff_timestamp="100.000000001",
        sip=SimpleNamespace(
            call_id="call-a",
            cseq="123 INVITE",
            cseq_method="INVITE",
            via_branch="branch-a",
            status_code="200",
        ),
        http=SimpleNamespace(
            request_uri="/lost",
            response_in="43",
        ),
        tcp=SimpleNamespace(
            stream="7",
        ),
    )


@pytest.mark.parametrize(
    ("extract", "field", "expected"),
    [
        ("sip_field", "call_id", "sip.call_id"),
        ("sip_field", "cseq", "sip.cseq"),
        ("sip_field", "via_branch", "sip.via_branch"),
        ("packet_field", "sip.call_id", "sip.call_id"),
        ("packet_field", "tcp.stream", "tcp.stream"),
        (
            "packet_field",
            "packet.timestamp",
            "packet.timestamp",
        ),
    ],
)
def test_evidence_operand_field_mapping(
    extract,
    field,
    expected,
):
    operand = EvidenceOperand.from_dict(
        {
            "$evidence": "stimulus",
            "extract": extract,
            "field": field,
        }
    )

    assert operand.evidence_id == "stimulus"
    assert operand.extract == extract
    assert operand.field == field
    assert operand.packet_field == expected


@pytest.mark.parametrize(
    ("extract", "field", "expected"),
    [
        ("sip_field", "call_id", "call-a"),
        ("sip_field", "cseq", 123),
        ("sip_field", "status_code", 200),
        ("sip_field", "via_branch", "branch-a"),
        ("packet_field", "sip.call_id", "call-a"),
        ("packet_field", "packet.number", 42),
        (
            "packet_field",
            "packet.timestamp",
            Decimal("100.000000001"),
        ),
        ("packet_field", "tcp.stream", 7),
        ("packet_field", "http.response_in", 43),
        ("packet_field", "http.request_uri", "/lost"),
    ],
)
def test_evidence_operand_extraction(
    packet,
    extract,
    field,
    expected,
):
    operand = EvidenceOperand.from_dict(
        {
            "$evidence": "stimulus",
            "extract": extract,
            "field": field,
        }
    )

    result = operand.extract_value(packet)

    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize(
    "packet",
    [
        None,
        SimpleNamespace(),
        SimpleNamespace(sip=SimpleNamespace()),
        SimpleNamespace(sip=SimpleNamespace(call_id=None)),
        SimpleNamespace(sip=SimpleNamespace(call_id="")),
    ],
)
def test_missing_evidence_operand_value(packet):
    operand = EvidenceOperand.from_dict(
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
            "field": "call_id",
        }
    )

    assert operand.extract_value(packet) is None


def test_invalid_captured_operand():
    operand = EvidenceOperand.from_dict(
        {
            "$evidence": "stimulus",
            "extract": "packet_field",
            "field": "tcp.stream",
        }
    )

    packet = SimpleNamespace(tcp=SimpleNamespace(stream="invalid"))

    assert operand.extract_value(packet) is None


@pytest.mark.parametrize(
    "spec",
    [
        None,
        [],
        {},
        {
            "extract": "sip_field",
            "field": "call_id",
        },
        {
            "$evidence": "",
            "extract": "sip_field",
            "field": "call_id",
        },
        {
            "$evidence": "   ",
            "extract": "sip_field",
            "field": "call_id",
        },
        {
            "$evidence": 123,
            "extract": "sip_field",
            "field": "call_id",
        },
        {
            "$evidence": "stimulus",
            "field": "call_id",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
            "field": "",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
            "field": "unknown",
        },
        {
            "$evidence": "stimulus",
            "extract": "packet_field",
            "field": "unknown.field",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
            "field": "sip.call_id",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_header",
            "field": "Call-ID",
        },
        {
            "$evidence": "stimulus",
            "extract": "first",
            "field": "call_id",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
            "field": 123,
        },
        {
            "$evidence": "stimulus",
            "extract": [],
            "field": "call_id",
        },
        {
            "$evidence": "stimulus",
            "extract": "sip_field",
            "field": "call_id",
            "unexpected": True,
        },
    ],
)
def test_invalid_evidence_operand(spec):
    with pytest.raises(ValueError):
        EvidenceOperand.from_dict(spec)


def test_evidence_operand_serialization():
    spec = {
        "$evidence": "stimulus",
        "extract": "sip_field",
        "field": "call_id",
    }

    operand = EvidenceOperand.from_dict(spec)

    assert operand.to_dict() == spec

    assert EvidenceOperand.from_dict(operand.to_dict()) == operand


def test_evidence_operand_source_not_modified():
    spec = {
        "$evidence": "stimulus",
        "extract": "sip_field",
        "field": "call_id",
    }

    original = dict(spec)

    EvidenceOperand.from_dict(spec)

    assert spec == original


def test_invalid_direct_construction():
    with pytest.raises(ValueError):
        EvidenceOperand(
            evidence_id="stimulus",
            extract="packet_field",
            field="unknown.field",
        )


@pytest.mark.parametrize(
    "use_mapping",
    [False, True],
)
def test_raw_field_preserves_original_object(use_mapping):
    raw_value = object()

    if use_mapping:
        layer = {"call_id": raw_value}
    else:
        layer = SimpleNamespace(call_id=raw_value)

    assert get_raw_field(layer, "call_id") is raw_value


def test_raw_field_preserves_empty_string():
    layer = SimpleNamespace(call_id="")

    assert get_raw_field(layer, "call_id") == ""


@pytest.mark.parametrize(
    "layer",
    [
        None,
        {},
        SimpleNamespace(),
    ],
)
def test_missing_raw_field(layer):
    assert get_raw_field(layer, "call_id") is None


@pytest.mark.parametrize(
    "field",
    [
        "call_id",
        "cseq",
        "custom_field",
    ],
)
def test_legacy_parameter_extraction_preserves_raw_value(
    field,
):
    raw_value = object()

    packet = SimpleNamespace(sip=SimpleNamespace(**{field: raw_value}))

    evidence_service = SimpleNamespace(resolve=lambda evidence_id: [packet])

    parameter_service = DeclarativeParameterService(
        evidence_service=evidence_service,
        lab_config=SimpleNamespace(),
    )

    result = parameter_service.prepare(
        parameters={
            "value": {
                "$evidence": "stimulus",
                "extract": "sip_field",
                "field": field,
            }
        },
        evidence_ids=["stimulus"],
    )

    assert result["value"] is raw_value
