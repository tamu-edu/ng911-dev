import logging
from types import SimpleNamespace

import pytest

from services.config.types.test_description import (
    EvidenceFilter,
    VariationReference,
)
from services.message_collector_service import (
    MessageCollectorService,
)
from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_predicates import PacketPredicate
from services.test_services.declarative_evidence_service import (
    DeclarativeEvidenceService,
    EvidenceResolutionError,
)

SRC_IF = "IF_OSP_BCF"
DST_IF = "IF_BCF_OSP"

LOGGER_NAME = "LoggerService"


def make_packet(
    number,
    call_id="call-a",
    method="INVITE",
):
    sip = {
        "method": method,
    }

    if call_id is not None:
        sip["call_id"] = call_id

    return SimpleNamespace(
        number=str(number),
        sniff_timestamp=str(number),
        sip=SimpleNamespace(**sip),
    )


def static(field, value, operator="equals"):
    return PacketPredicate(
        field=field,
        operator=operator,
        value=value,
    )


def dynamic(
    evidence_id,
    field="sip.call_id",
    operator="equals",
    select="first",
    index=None,
):
    return PacketPredicate(
        field=field,
        operator=operator,
        value=EvidenceOperand(
            evidence_id=evidence_id,
            extract="packet_field",
            field=field,
            select=select,
            index=index,
        ),
    )


def make_evidence(
    evidence_id,
    predicates=None,
    **kwargs,
):
    return EvidenceFilter(
        **{
            "id": evidence_id,
            "message_type": "stimulus",
            "src_interface": SRC_IF,
            "dst_interface": DST_IF,
            "packet_type": "SIP",
            "predicates": predicates or [],
            **kwargs,
        }
    )


def diagnostic_records(
    caplog,
    event=None,
    evidence_id=None,
):
    records = [
        record
        for record in caplog.records
        if record.name == LOGGER_NAME and "[EvidenceResolution]" in record.getMessage()
    ]

    if event is not None:
        records = [record for record in records if f"[{event}]" in record.getMessage()]

    if evidence_id is not None:
        records = [
            record
            for record in records
            if (f"evidence={evidence_id} " in record.getMessage())
        ]

    return records


@pytest.fixture
def build_service(monkeypatch, caplog):
    caplog.set_level(
        logging.DEBUG,
        logger=LOGGER_NAME,
    )

    def build(
        evidence_definitions,
        packets,
    ):
        interfaces = {
            SRC_IF: {"ip": "10.0.0.1"},
            DST_IF: {"ip": "10.0.0.2"},
        }

        def collect(
            self,
            src_interface,
            dst_interface,
        ):
            return list(packets)

        monkeypatch.setattr(
            MessageCollectorService,
            "get_directional_packets",
            collect,
        )

        pcap = SimpleNamespace(
            capture=object(),
        )

        lab = SimpleNamespace(
            get_interfaces_data=lambda: interfaces,
        )

        variation = VariationReference(
            name="VAR_DIAGNOSTICS",
            ref="VAR_DIAGNOSTICS.yaml",
            filtering_options=evidence_definitions,
        )

        return DeclarativeEvidenceService(
            pcap_service=pcap,
            lab_config=lab,
            variation=variation,
        )

    return build


def test_no_candidate_packets_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
        ],
        [],
    )

    assert service.resolve("source") == []

    records = diagnostic_records(
        caplog,
        "NO_CANDIDATES",
        "source",
    )

    assert len(records) == 1

    message = records[0].getMessage()

    assert "variation=VAR_DIAGNOSTICS" in message
    assert "protocol=SIP" in message

    assert not diagnostic_records(
        caplog,
        "NO_LEGACY_MATCHES",
        "source",
    )


def test_no_legacy_matches_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                sip_method="BYE",
            ),
        ],
        [
            make_packet(1, method="INVITE"),
        ],
    )

    assert service.resolve("source") == []

    records = diagnostic_records(
        caplog,
        "NO_LEGACY_MATCHES",
        "source",
    )

    assert len(records) == 1
    assert "candidates=1" in records[0].getMessage()

    assert not diagnostic_records(
        caplog,
        "NO_CANDIDATES",
        "source",
    )


def test_no_static_predicate_matches_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                predicates=[
                    static("packet.number", 999),
                ],
            ),
        ],
        [
            make_packet(1),
        ],
    )

    assert service.resolve("source") == []

    records = diagnostic_records(
        caplog,
        "NO_PREDICATE_MATCHES",
        "source",
    )

    assert len(records) == 1

    message = records[0].getMessage()

    assert "candidates=1" in message
    assert "predicates=1" in message


def test_no_dynamic_predicate_matches_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                predicates=[
                    static("packet.number", 1),
                ],
            ),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic(
                        "source",
                        operator="not_equals",
                    ),
                ],
            ),
        ],
        [
            make_packet(1),
            make_packet(2),
        ],
    )

    assert service.resolve("dependent") == []

    assert (
        len(
            diagnostic_records(
                caplog,
                "NO_PREDICATE_MATCHES",
                "dependent",
            )
        )
        == 1
    )

    assert not diagnostic_records(
        caplog,
        "OPERAND_UNAVAILABLE",
        "dependent",
    )


def test_successful_resolution_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
        ],
        [
            make_packet(1),
            make_packet(2),
        ],
    )

    assert len(service.resolve("source")) == 2

    records = diagnostic_records(
        caplog,
        "RESOLVED",
        "source",
    )

    assert len(records) == 1
    assert "matches=2" in records[0].getMessage()

    assert records[0].levelno == logging.DEBUG


def test_empty_dependency_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                predicates=[
                    static("packet.number", 999),
                ],
            ),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("source"),
                ],
            ),
        ],
        [
            make_packet(1),
        ],
    )

    assert service.resolve("dependent") == []

    records = diagnostic_records(
        caplog,
        "EMPTY_DEPENDENCY",
        "dependent",
    )

    assert len(records) == 1

    message = records[0].getMessage()

    assert "source=source" in message
    assert "predicate=0" in message
    assert "field=sip.call_id" in message

    assert (
        len(
            diagnostic_records(
                caplog,
                "UNRESOLVED_PREDICATES",
                "dependent",
            )
        )
        == 1
    )


def test_selection_unavailable_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic(
                        "source",
                        select="index",
                        index=99,
                    ),
                ],
            ),
        ],
        [
            make_packet(1),
        ],
    )

    assert service.resolve("dependent") == []

    records = diagnostic_records(
        caplog,
        "SELECTION_UNAVAILABLE",
        "dependent",
    )

    assert len(records) == 1

    message = records[0].getMessage()

    assert "selector=index" in message
    assert "index=99" in message
    assert "candidates=1" in message

    assert not diagnostic_records(
        caplog,
        "OPERAND_UNAVAILABLE",
        "dependent",
    )


def test_operand_unavailable_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("source"),
                ],
            ),
        ],
        [
            make_packet(
                1,
                call_id=None,
            ),
        ],
    )

    assert service.resolve("dependent") == []

    records = diagnostic_records(
        caplog,
        "OPERAND_UNAVAILABLE",
        "dependent",
    )

    assert len(records) == 1

    message = records[0].getMessage()

    assert "field=sip.call_id" in message
    assert "selector=first" in message

    assert not diagnostic_records(
        caplog,
        "SELECTION_UNAVAILABLE",
        "dependent",
    )


def test_multiple_unavailable_operands_diagnostic(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "empty_source",
                predicates=[
                    static("packet.number", 999),
                ],
            ),
            make_evidence("missing_field_source"),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("empty_source"),
                    dynamic("missing_field_source"),
                ],
            ),
        ],
        [
            make_packet(
                1,
                call_id=None,
            ),
        ],
    )

    assert service.resolve("dependent") == []

    empty_records = diagnostic_records(
        caplog,
        "EMPTY_DEPENDENCY",
        "dependent",
    )

    operand_records = diagnostic_records(
        caplog,
        "OPERAND_UNAVAILABLE",
        "dependent",
    )

    assert len(empty_records) == 1
    assert len(operand_records) == 1

    assert "predicate=0" in (empty_records[0].getMessage())

    assert "predicate=1" in (operand_records[0].getMessage())


def test_unavailable_operand_does_not_log_predicate_mismatch(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                predicates=[
                    static("packet.number", 999),
                ],
            ),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("source"),
                ],
            ),
        ],
        [
            make_packet(1),
        ],
    )

    assert service.resolve("dependent") == []

    assert not diagnostic_records(
        caplog,
        "NO_PREDICATE_MATCHES",
        "dependent",
    )


@pytest.mark.parametrize(
    "has_packets",
    [True, False],
)
def test_cached_resolution_does_not_repeat_diagnostics(
    build_service,
    caplog,
    has_packets,
):
    service = build_service(
        [
            make_evidence("source"),
        ],
        [make_packet(1)] if has_packets else [],
    )

    first = service.resolve("source")

    initial_count = len(diagnostic_records(caplog))

    second = service.resolve("source")

    assert first is second
    assert initial_count > 0

    assert len(diagnostic_records(caplog)) == initial_count


def test_cache_invalidation_repeats_resolution_diagnostics(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
        ],
        [
            make_packet(1),
        ],
    )

    service.resolve("source")

    service.clear_cache()

    service.resolve("source")

    assert (
        len(
            diagnostic_records(
                caplog,
                "RESOLVED",
                "source",
            )
        )
        == 2
    )


def test_shared_dependency_diagnostic_emitted_once(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
            make_evidence(
                "left",
                predicates=[
                    dynamic("source"),
                ],
            ),
            make_evidence(
                "right",
                predicates=[
                    dynamic("source"),
                ],
            ),
        ],
        [
            make_packet(1),
        ],
    )

    service.resolve_all()

    assert (
        len(
            diagnostic_records(
                caplog,
                "RESOLVED",
                "source",
            )
        )
        == 1
    )


def test_empty_collection_does_not_hide_invalid_predicate(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                predicates=[
                    static(
                        "unknown.field",
                        "invalid",
                    ),
                ],
            ),
        ],
        [],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="Unsupported packet field",
    ):
        service.resolve("source")

    assert diagnostic_records(
        caplog,
        "NO_CANDIDATES",
        "source",
    )

    assert not diagnostic_records(
        caplog,
        "RESOLVED",
        "source",
    )


def test_missing_operand_does_not_hide_invalid_dependency(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence(
                "source",
                predicates=[
                    static("packet.number", 999),
                ],
            ),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("source"),
                    dynamic("unknown"),
                ],
            ),
        ],
        [
            make_packet(1),
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="Unknown evidence ID",
    ):
        service.resolve("dependent")

    assert diagnostic_records(
        caplog,
        "EMPTY_DEPENDENCY",
        "dependent",
    )

    assert not diagnostic_records(
        caplog,
        "RESOLVED",
        "dependent",
    )


def test_diagnostics_do_not_expose_operand_values(
    build_service,
    caplog,
):
    captured_value = "sensitive-captured-call-id"

    service = build_service(
        [
            make_evidence("source"),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("source"),
                ],
            ),
        ],
        [
            make_packet(
                1,
                call_id=captured_value,
            ),
        ],
    )

    assert len(service.resolve("dependent")) == 1

    records = diagnostic_records(caplog)

    assert records

    assert all(captured_value not in record.getMessage() for record in records)


def test_missing_evidence_diagnostics_are_debug(
    build_service,
    caplog,
):
    service = build_service(
        [
            make_evidence("source"),
            make_evidence(
                "dependent",
                predicates=[
                    dynamic("source"),
                ],
            ),
        ],
        [],
    )

    assert service.resolve("dependent") == []

    records = diagnostic_records(caplog)

    assert records

    assert all(record.levelno == logging.DEBUG for record in records)
