import pytest

from services.config.types.test_description import (
    TestDescription as TDModel,
)


def make_evidence(
    evidence_id,
    dependencies=None,
):
    return {
        "id": evidence_id,
        "message_type": "stimulus",
        "src_interface": "IF_OSP_BCF",
        "dst_interface": "IF_BCF_OSP",
        "packet_type": "SIP",
        "predicates": [
            {
                "field": "sip.call_id",
                "operator": "equals",
                "value": {
                    "$evidence": dependency,
                    "extract": "sip_field",
                    "field": "call_id",
                },
            }
            for dependency in (dependencies or [])
        ],
    }


def make_description(evidence_definitions):
    data = {
        "test_id": "DEPENDENCY_TEST",
        "definitions": {},
        "variations": [
            {
                "name": "VAR_001",
                "ref": "VAR_001.yaml",
                "filtering_options": evidence_definitions,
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

    return TDModel.from_dict(data)


# ---------------------------------------------------------
# Valid dependency graphs
# ---------------------------------------------------------


def test_independent_evidence():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b"),
            make_evidence("c"),
        ]
    )

    description.validate()


def test_direct_dependency():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a"]),
        ]
    )

    description.validate()


def test_forward_dependency():
    description = make_description(
        [
            make_evidence("b", ["a"]),
            make_evidence("a"),
        ]
    )

    description.validate()


def test_transitive_dependencies():
    description = make_description(
        [
            make_evidence("c", ["b"]),
            make_evidence("b", ["a"]),
            make_evidence("a"),
        ]
    )

    description.validate()


def test_multiple_dependencies():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b"),
            make_evidence("c", ["a", "b"]),
        ]
    )

    description.validate()


def test_repeated_dependency():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a", "a"]),
        ]
    )

    description.validate()


def test_diamond_dependency_graph():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a"]),
            make_evidence("c", ["a"]),
            make_evidence("d", ["b", "c"]),
        ]
    )

    description.validate()


def test_disconnected_dependency_graphs():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a"]),
            make_evidence("c"),
            make_evidence("d", ["c"]),
            make_evidence("independent"),
        ]
    )

    description.validate()


# ---------------------------------------------------------
# Invalid dependency graphs
# ---------------------------------------------------------


def test_unknown_evidence_dependency():
    description = make_description(
        [
            make_evidence("a", ["missing"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Unknown evidence dependency",
    ) as exc:
        description.validate()

    message = str(exc.value)

    assert "VAR_001/a/predicates[0]" in message
    assert "missing" in message


def test_unknown_dependency_after_valid_dependency():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a", "missing"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Unknown evidence dependency",
    ) as exc:
        description.validate()

    assert "VAR_001/b/predicates[1]" in str(exc.value)


def test_self_dependency():
    description = make_description(
        [
            make_evidence("a", ["a"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Circular evidence dependency",
    ) as exc:
        description.validate()

    assert "a -> a" in str(exc.value)


def test_two_node_cycle():
    description = make_description(
        [
            make_evidence("a", ["b"]),
            make_evidence("b", ["a"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Circular evidence dependency",
    ) as exc:
        description.validate()

    assert "a -> b -> a" in str(exc.value)


def test_three_node_cycle():
    description = make_description(
        [
            make_evidence("a", ["b"]),
            make_evidence("b", ["c"]),
            make_evidence("c", ["a"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Circular evidence dependency",
    ) as exc:
        description.validate()

    assert "a -> b -> c -> a" in str(exc.value)


def test_cycle_with_external_dependency():
    description = make_description(
        [
            make_evidence("root", ["a"]),
            make_evidence("a", ["b"]),
            make_evidence("b", ["a"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Circular evidence dependency",
    ) as exc:
        description.validate()

    assert "a -> b -> a" in str(exc.value)


def test_cycle_in_disconnected_graph():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a"]),
            make_evidence("c", ["d"]),
            make_evidence("d", ["c"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Circular evidence dependency",
    ) as exc:
        description.validate()

    assert "c -> d -> c" in str(exc.value)


def test_duplicate_evidence_ids():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("a"),
            make_evidence("b", ["a"]),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Duplicate evidence ID",
    ):
        description.validate()


def test_unknown_dependency_and_cycle():
    description = make_description(
        [
            make_evidence("a", ["b", "missing"]),
            make_evidence("b", ["a"]),
        ]
    )

    with pytest.raises(ValueError) as exc:
        description.validate()

    message = str(exc.value)

    assert "Unknown evidence dependency" in message
    assert "Circular evidence dependency" in message


# ---------------------------------------------------------
# Variation isolation
# ---------------------------------------------------------


def test_cross_variation_dependency():
    description = make_description(
        [
            make_evidence("a", ["external"]),
        ]
    )

    data = description.to_dict()

    data["variations"].append(
        {
            "name": "VAR_002",
            "ref": "VAR_002.yaml",
            "filtering_options": [
                make_evidence("external"),
            ],
        }
    )

    data["requirements"][0]["variations"].append("VAR_002")

    description = TDModel.from_dict(data)

    with pytest.raises(
        ValueError,
        match="Unknown evidence dependency",
    ) as exc:
        description.validate()

    assert "VAR_001/a/predicates[0]" in str(exc.value)


def test_same_evidence_ids_in_different_variations():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a"]),
        ]
    )

    data = description.to_dict()

    data["variations"].append(
        {
            "name": "VAR_002",
            "ref": "VAR_002.yaml",
            "filtering_options": [
                make_evidence("b"),
                make_evidence("a", ["b"]),
            ],
        }
    )

    data["requirements"][0]["variations"].append("VAR_002")

    description = TDModel.from_dict(data)

    description.validate()


# ---------------------------------------------------------
# Configuration preservation
# ---------------------------------------------------------


def test_dependency_validation_preserves_order():
    description = make_description(
        [
            make_evidence("c", ["b"]),
            make_evidence("b", ["a"]),
            make_evidence("a"),
        ]
    )

    description.validate()

    assert [
        evidence.id for evidence in description.variations[0].filtering_options
    ] == ["c", "b", "a"]


def test_dependency_validation_does_not_modify_configuration():
    description = make_description(
        [
            make_evidence("a"),
            make_evidence("b", ["a"]),
            make_evidence("c", ["a", "b"]),
        ]
    )

    original = description.to_dict()

    description.validate()
    description.validate()

    assert description.to_dict() == original
