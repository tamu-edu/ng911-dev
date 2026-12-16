from copy import deepcopy

import pytest

from services.config.config_service import ConfigService
from services.config.schemas.config_schemas import (
    TEST_DESCRIPTION_SCHEMA,
)
from services.config.types.test_description import (
    TestDescription as TDModel,
)
from services.messages.packet_predicates import PacketPredicate
from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_predicates import (
    prepare_predicate,
    validate_predicate,
)


@pytest.fixture
def td_data():
    return {
        "test_id": "FILTERING_TEST",
        "definitions": {},
        "variations": [
            {
                "name": "VAR_001",
                "ref": "VAR_001.yaml",
                "filtering_options": [
                    {
                        "id": "stimulus_invite",
                        "message_type": "stimulus",
                        "src_interface": "IF_OSP_BCF",
                        "dst_interface": "IF_BCF_OSP",
                        "sip_method": "INVITE",
                    },
                    {
                        "id": "source_evidence",
                        "message_type": "stimulus",
                        "src_interface": "IF_OSP_BCF",
                        "dst_interface": "IF_BCF_OSP",
                        "packet_type": "SIP",
                    },
                ],
            }
        ],
        "requirements": [
            {
                "name": "RQ_001",
                "variations": ["VAR_001"],
                "checks": [],
            }
        ],
    }


def set_predicates(data, predicates):
    data["variations"][0]["filtering_options"][0]["predicates"] = predicates


def validate_schema(data):
    # Exercise the same strict schema validation
    # used by ConfigService.load_test_description().
    ConfigService._ConfigService__validate_declarative_schema(
        data=data,
        schema=TEST_DESCRIPTION_SCHEMA,
        context="Filtering configuration test",
    )


def load_description(data):
    validate_schema(data)

    description = TDModel.from_dict(data)
    description.validate()

    return description


def get_evidence(description):
    return description.variations[0].filtering_options[0]


def test_legacy_evidence_configuration(td_data):
    description = load_description(td_data)
    evidence = get_evidence(description)

    assert evidence.id == "stimulus_invite"
    assert evidence.sip_method == "INVITE"
    assert evidence.predicates == []


def test_empty_predicates(td_data):
    set_predicates(td_data, [])

    description = load_description(td_data)

    assert get_evidence(description).predicates == []


def test_predicate_configuration(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": "call-a",
            }
        ],
    )

    description = load_description(td_data)

    assert get_evidence(description).predicates == [
        PacketPredicate(
            field="sip.call_id",
            operator="equals",
            value="call-a",
        )
    ]


def test_multiple_predicate_configuration(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": "call-a",
            },
            {
                "field": "sip.cseq",
                "operator": "greater_than",
                "value": 10,
            },
        ],
    )

    description = load_description(td_data)

    assert len(get_evidence(description).predicates) == 2


@pytest.mark.parametrize(
    "predicate",
    [
        {
            "field": "sip.call_id",
            "operator": "equals",
            "value": "call-a",
        },
        {
            "field": "sip.status_code",
            "operator": "equals",
            "value": 200,
        },
        {
            "field": "sip.status_code",
            "operator": "equals",
            "value": "200",
        },
        {
            "field": "sip.status_code",
            "operator": "in",
            "value": [200, 202, 204],
        },
        {
            "field": "sip.call_id",
            "operator": "exists",
        },
        {
            "field": "sip.call_id",
            "operator": "exists",
            "value": None,
        },
        {
            "field": "sip.call_id",
            "operator": "exists",
            "value": False,
        },
        {
            "field": "sip.call_id",
            "operator": "matches",
            "value": r"^call-",
        },
        {
            "field": "packet.timestamp",
            "operator": "greater_than",
            "value": "100.000000001",
        },
        {
            "field": "packet.timestamp",
            "operator": "greater_than",
            "value": 100.5,
        },
    ],
)
def test_valid_predicate_configuration(td_data, predicate):
    set_predicates(td_data, [predicate])

    description = load_description(td_data)

    assert isinstance(
        get_evidence(description).predicates[0],
        PacketPredicate,
    )


@pytest.mark.parametrize(
    "predicate",
    [
        {
            "field": "unknown.field",
            "operator": "equals",
            "value": "test",
        },
        {
            "field": "sip.call_id",
            "operator": "unknown_operator",
            "value": "call-a",
        },
        {
            "field": "sip.call_id",
            "operator": "greater_than",
            "value": "call-a",
        },
        {
            "field": "sip.cseq",
            "operator": "equals",
            "value": "invalid",
        },
        {
            "field": "sip.cseq",
            "operator": "equals",
            "value": True,
        },
        {
            "field": "sip.call_id",
            "operator": "equals",
        },
        {
            "field": "sip.call_id",
            "operator": "equals",
            "value": None,
        },
        {
            "field": "sip.call_id",
            "operator": "exists",
            "value": "true",
        },
        {
            "field": "sip.call_id",
            "operator": "in",
            "value": [],
        },
        {
            "field": "sip.call_id",
            "operator": "matches",
            "value": "[invalid",
        },
        {
            "field": "packet.timestamp",
            "operator": "equals",
            "value": "NaN",
        },
    ],
)
def test_invalid_predicate_semantics(td_data, predicate):
    set_predicates(td_data, [predicate])

    with pytest.raises(
        ValueError,
        match=r"VAR_001/stimulus_invite/predicates\[0\]",
    ):
        load_description(td_data)


@pytest.mark.parametrize(
    "predicates",
    [
        None,
        "invalid",
        {},
        [None],
        ["invalid"],
        [[]],
        [
            {
                "operator": "equals",
                "value": "call-a",
            }
        ],
        [
            {
                "field": "sip.call_id",
                "value": "call-a",
            }
        ],
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": "call-a",
                "unknown": True,
            }
        ],
        [
            {
                "field": 123,
                "operator": "equals",
                "value": "call-a",
            }
        ],
    ],
)
def test_invalid_predicate_structure(td_data, predicates):
    set_predicates(td_data, predicates)

    with pytest.raises(ValueError):
        load_description(td_data)


def test_dynamic_predicate_configuration(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": {
                    "$evidence": "source_evidence",
                    "extract": "sip_field",
                    "field": "call_id",
                },
            }
        ],
    )

    description = load_description(td_data)

    predicate = get_evidence(description).predicates[0]

    assert isinstance(predicate, PacketPredicate)

    assert predicate.field == "sip.call_id"
    assert predicate.operator == "equals"

    assert isinstance(predicate.value, EvidenceOperand)

    assert predicate.value.evidence_id == "source_evidence"
    assert predicate.value.extract == "sip_field"
    assert predicate.value.field == "call_id"


def test_predicate_serialization_round_trip(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": "call-a",
            },
            {
                "field": "sip.status_code",
                "operator": "in",
                "value": [200, 202],
            },
        ],
    )

    original = load_description(td_data)

    serialized = original.to_dict()

    restored = TDModel.from_dict(serialized)
    restored.validate()

    assert get_evidence(restored).predicates == get_evidence(original).predicates


def test_configuration_input_not_modified(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": "call-a",
            }
        ],
    )

    original = deepcopy(td_data)

    load_description(td_data)

    assert td_data == original


# ---------------------------------------------------------
# M2.2 - Dynamic predicate configuration
# ---------------------------------------------------------


def make_dynamic_value(
    field="sip.call_id",
    extract="packet_field",
    evidence_id="source_evidence",
):
    return {
        "$evidence": evidence_id,
        "extract": extract,
        "field": field,
    }


@pytest.mark.parametrize(
    ("target_field", "operator", "source_field"),
    [
        ("sip.call_id", "equals", "sip.call_id"),
        ("sip.call_id", "not_equals", "sip.call_id"),
        ("sip.call_id", "contains", "sip.call_id"),
        ("sip.cseq", "equals", "sip.cseq"),
        ("sip.cseq", "greater_than", "sip.cseq"),
        ("sip.cseq", "greater_or_equal", "sip.cseq"),
        ("sip.cseq", "less_than", "sip.cseq"),
        ("sip.cseq", "less_or_equal", "sip.cseq"),
        ("tcp.stream", "equals", "tcp.stream"),
        ("packet.number", "equals", "http.response_in"),
        (
            "packet.timestamp",
            "greater_than",
            "packet.timestamp",
        ),
        ("http.request_uri", "equals", "http.request_uri"),
    ],
)
def test_valid_dynamic_predicate(
    td_data,
    target_field,
    operator,
    source_field,
):
    set_predicates(
        td_data,
        [
            {
                "field": target_field,
                "operator": operator,
                "value": make_dynamic_value(source_field),
            }
        ],
    )

    description = load_description(td_data)

    predicate = get_evidence(description).predicates[0]

    assert isinstance(predicate.value, EvidenceOperand)

    assert predicate.value.packet_field == source_field


@pytest.mark.parametrize(
    ("target_field", "operator", "source_field"),
    [
        ("sip.call_id", "equals", "tcp.stream"),
        ("tcp.stream", "equals", "sip.call_id"),
        ("packet.timestamp", "equals", "packet.number"),
        ("packet.number", "equals", "packet.timestamp"),
        ("sip.call_id", "greater_than", "sip.call_id"),
        ("sip.cseq", "contains", "sip.cseq"),
        ("sip.call_id", "in", "sip.call_id"),
        ("sip.call_id", "exists", "sip.call_id"),
        ("sip.call_id", "matches", "sip.call_id"),
        ("sip.call_id", "unknown_operator", "sip.call_id"),
        ("unknown.field", "equals", "sip.call_id"),
    ],
)
def test_invalid_dynamic_predicate(
    td_data,
    target_field,
    operator,
    source_field,
):
    set_predicates(
        td_data,
        [
            {
                "field": target_field,
                "operator": operator,
                "value": make_dynamic_value(source_field),
            }
        ],
    )

    with pytest.raises(
        ValueError,
        match=r"VAR_001/stimulus_invite/predicates\[0\]",
    ):
        load_description(td_data)


@pytest.mark.parametrize(
    "value",
    [
        {},
        {
            "$evidence": "source",
        },
        {
            "$evidence": "source",
            "extract": "packet_field",
        },
        {
            "$evidence": "source",
            "extract": "packet_field",
            "field": "unknown.field",
        },
        {
            "$evidence": "source",
            "extract": "unknown_extract",
            "field": "sip.call_id",
        },
        {
            "$evidence": "",
            "extract": "packet_field",
            "field": "sip.call_id",
        },
        {
            "$evidence": "source",
            "extract": "packet_field",
            "field": "sip.call_id",
            "unknown": True,
        },
    ],
)
def test_invalid_dynamic_operand_configuration(
    td_data,
    value,
):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": value,
            }
        ],
    )

    with pytest.raises(ValueError):
        load_description(td_data)


def test_mixed_static_and_dynamic_predicates(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": make_dynamic_value(),
            },
            {
                "field": "sip.status_code",
                "operator": "equals",
                "value": 200,
            },
        ],
    )

    description = load_description(td_data)

    dynamic, static = get_evidence(description).predicates

    assert isinstance(dynamic.value, EvidenceOperand)
    assert static.value == 200


def test_dynamic_predicate_serialization_round_trip(td_data):
    raw_predicates = [
        {
            "field": "sip.call_id",
            "operator": "equals",
            "value": make_dynamic_value(),
        },
        {
            "field": "sip.status_code",
            "operator": "in",
            "value": [180, 183, 200],
        },
    ]

    set_predicates(td_data, raw_predicates)

    original = load_description(td_data)

    serialized = original.to_dict()

    serialized_predicates = serialized["variations"][0]["filtering_options"][0][
        "predicates"
    ]

    assert serialized_predicates == raw_predicates

    restored = TDModel.from_dict(serialized)
    restored.validate()

    assert get_evidence(restored).predicates == get_evidence(original).predicates


def test_dynamic_configuration_input_not_modified(td_data):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": make_dynamic_value(),
            }
        ],
    )

    original = deepcopy(td_data)

    load_description(td_data)

    assert td_data == original


def test_validate_dynamic_predicate():
    predicate = PacketPredicate(
        field="sip.call_id",
        operator="equals",
        value=EvidenceOperand(
            evidence_id="source",
            extract="sip_field",
            field="call_id",
        ),
    )

    validate_predicate(predicate)


def test_prepare_rejects_unresolved_dynamic_predicate():
    predicate = PacketPredicate(
        field="sip.call_id",
        operator="equals",
        value=EvidenceOperand(
            evidence_id="source",
            extract="sip_field",
            field="call_id",
        ),
    )

    with pytest.raises(
        ValueError,
        match="Unresolved dynamic operand",
    ):
        prepare_predicate(predicate)


def test_validate_static_predicate():
    validate_predicate(
        PacketPredicate(
            field="sip.call_id",
            operator="equals",
            value="call-a",
        )
    )


def test_validate_invalid_static_predicate():
    with pytest.raises(ValueError):
        validate_predicate(
            PacketPredicate(
                field="sip.status_code",
                operator="equals",
                value="invalid",
            )
        )


# ---------------------------------------------------------
# M2.5 - Packet selection configuration
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("selection", "expected_selector", "expected_index"),
    [
        ({}, "first", None),
        ({"select": "first"}, "first", None),
        ({"select": "last"}, "last", None),
        ({"select": "earliest"}, "earliest", None),
        ({"select": "latest"}, "latest", None),
        (
            {"select": "index", "index": 0},
            "index",
            0,
        ),
        (
            {"select": "index", "index": 2},
            "index",
            2,
        ),
    ],
)
def test_dynamic_packet_selection_configuration(
    td_data,
    selection,
    expected_selector,
    expected_index,
):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": {
                    **make_dynamic_value(),
                    **selection,
                },
            }
        ],
    )

    description = load_description(td_data)

    operand = get_evidence(description).predicates[0].value

    assert isinstance(operand, EvidenceOperand)
    assert operand.select == expected_selector
    assert operand.index == expected_index


@pytest.mark.parametrize(
    "selection",
    [
        {"select": "unknown"},
        {"select": None},
        {"select": "index"},
        {"select": "index", "index": -1},
        {"select": "index", "index": True},
        {"select": "index", "index": "1"},
        {"select": "first", "index": 0},
        {"select": "last", "index": 0},
        {"index": 1},
    ],
)
def test_invalid_dynamic_packet_selection_configuration(
    td_data,
    selection,
):
    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": {
                    **make_dynamic_value(),
                    **selection,
                },
            }
        ],
    )

    with pytest.raises(ValueError):
        load_description(td_data)


@pytest.mark.parametrize(
    "selection",
    [
        {},
        {"select": "last"},
        {"select": "earliest"},
        {"select": "latest"},
        {"select": "index", "index": 0},
        {"select": "index", "index": 2},
    ],
)
def test_packet_selection_serialization(
    td_data,
    selection,
):
    value = {
        **make_dynamic_value(),
        **selection,
    }

    set_predicates(
        td_data,
        [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": value,
            }
        ],
    )

    description = load_description(td_data)

    serialized = description.to_dict()

    serialized_value = serialized["variations"][0]["filtering_options"][0][
        "predicates"
    ][0]["value"]

    assert serialized_value == value

    restored = TDModel.from_dict(serialized)
    restored.validate()

    assert get_evidence(restored).predicates == get_evidence(description).predicates


def test_default_packet_selection_serialization():
    operand = EvidenceOperand(
        evidence_id="source",
        extract="sip_field",
        field="call_id",
        select="first",
    )

    assert operand.to_dict() == {
        "$evidence": "source",
        "extract": "sip_field",
        "field": "call_id",
    }
