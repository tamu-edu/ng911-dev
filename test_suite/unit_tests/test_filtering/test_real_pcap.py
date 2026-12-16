from decimal import Decimal
from pathlib import Path

import pytest

from enums import PacketTypeEnum
from services.config.types.lab_config import LabConfig
from services.config.types.test_description import (
    EvidenceFilter,
    VariationReference,
)
from services.message_collector_service import MessageCollectorService
from services.messages.evidence_operand import EvidenceOperand
from services.messages.packet_fetcher import PacketFetcher
from services.messages.packet_fields import get_packet_field
from services.messages.packet_predicates import PacketPredicate
from services.pcap_service import PcapCaptureService
from services.test_services.declarative_evidence_service import (
    DeclarativeEvidenceService,
)

PCAP_FILE = (
    Path(__file__).resolve().parents[2]
    / "pcaps"
    / "BCF_006"
    / "REINVITE_ACK_BCF_006_pass.pcap"
)

OSP_IP = "192.168.56.3"
BCF_IP = "192.168.56.1"
LOG_IP = "192.168.56.2"

CALL_ID = "1-8983@192.168.56.3"

SIP_REQUEST_FRAMES = [8, 48, 80, 117, 149]
SIP_RESPONSE_FRAMES = [46, 114, 181]


# ---------------------------------------------------------
# Fixtures
# ---------------------------------------------------------


@pytest.fixture(scope="module")
def lab_config():
    return LabConfig.from_dict(
        {
            "lab_config": {
                "test_suite_host_ip": OSP_IP,
                "pca_certificate_file": None,
                "pca_certificate_key": None,
                "entities": [
                    {
                        "name": name,
                        "mode": mode,
                        "role": role,
                        "function": name,
                        "interfaces": [
                            {
                                "name": interface,
                                "ip": ip,
                            }
                            for interface in interfaces
                        ],
                    }
                    for name, mode, role, ip, interfaces in [
                        (
                            "OSP",
                            "STUB_SERVER",
                            ["SENDER"],
                            OSP_IP,
                            ["IF_OSP_BCF"],
                        ),
                        (
                            "BCF",
                            "IUT",
                            ["IUT"],
                            BCF_IP,
                            [
                                "IF_BCF_OSP",
                                "IF_BCF_LOG",
                            ],
                        ),
                        (
                            "LOG",
                            "STUB_SERVER",
                            ["RECEIVER"],
                            LOG_IP,
                            ["IF_LOG_BCF"],
                        ),
                    ]
                ],
            }
        }
    )


@pytest.fixture(scope="module")
def pcap_service(lab_config):
    assert PCAP_FILE.is_file(), PCAP_FILE

    service = PcapCaptureService(
        pcap_file=str(PCAP_FILE),
        lab_config=lab_config,
        io_mode=False,
    )

    try:
        assert service.get_capture() is not None
        yield service

    finally:
        service.close_capture()


@pytest.fixture(scope="module")
def collector(pcap_service, lab_config):
    return MessageCollectorService(
        interfaces=["IF_OSP_BCF"],
        pcap_service=pcap_service,
        lab_config=lab_config,
        packet_type=PacketTypeEnum.SIP,
    )


@pytest.fixture(scope="module")
def sip_requests(collector):
    packets = collector.get_directional_packets(
        "IF_OSP_BCF",
        "IF_BCF_OSP",
    )

    # Isolate the original OSP -> BCF TCP connection.
    packets = collector.filter_packets(
        packets,
        [
            static("tcp.srcport", 5090),
            static("tcp.dstport", 5060),
        ],
    )

    assert frame_numbers(packets) == SIP_REQUEST_FRAMES

    return packets


@pytest.fixture(scope="module")
def sip_responses(collector):
    packets = collector.get_directional_packets(
        "IF_BCF_OSP",
        "IF_OSP_BCF",
    )

    packets = collector.filter_packets(
        packets,
        [
            static("tcp.srcport", 5060),
            static("tcp.dstport", 5090),
        ],
    )

    assert frame_numbers(packets) == SIP_RESPONSE_FRAMES

    return packets


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------


def frame_numbers(packets):
    return [int(packet.number) for packet in packets]


def static(field, value=None, operator="equals"):
    return PacketPredicate(
        field=field,
        operator=operator,
        value=value,
    )


def dynamic(
    evidence_id,
    field,
    source_field=None,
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
            field=source_field or field,
            select=select,
            index=index,
        ),
    )


def evidence(
    evidence_id,
    predicates=None,
    reverse=False,
    protocol="SIP",
    **kwargs,
):
    if protocol == "HTTP":
        src, dst = "IF_BCF_LOG", "IF_LOG_BCF"
        defaults = []
    else:
        src, dst = "IF_OSP_BCF", "IF_BCF_OSP"

        defaults = [
            static(
                "tcp.srcport",
                5060 if reverse else 5090,
            ),
            static(
                "tcp.dstport",
                5090 if reverse else 5060,
            ),
        ]

    if reverse:
        src, dst = dst, src

    return EvidenceFilter(
        id=evidence_id,
        message_type="response" if reverse else "stimulus",
        src_interface=src,
        dst_interface=dst,
        packet_type=protocol,
        predicates=[
            *defaults,
            *(predicates or []),
        ],
        **kwargs,
    )


def build_service(pcap_service, lab_config, definitions):
    return DeclarativeEvidenceService(
        pcap_service=pcap_service,
        lab_config=lab_config,
        variation=VariationReference(
            name="VAR_REAL_PCAP",
            ref="VAR_REAL_PCAP.yaml",
            filtering_options=definitions,
        ),
    )


# ---------------------------------------------------------
# Actual PyShark field extraction
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("packet.number", 8),
        ("ip.src", OSP_IP),
        ("ip.dst", BCF_IP),
        ("tcp.srcport", 5090),
        ("tcp.dstport", 5060),
        ("sip.call_id", CALL_ID),
        ("sip.method", "INVITE"),
        ("sip.cseq", 1),
        ("sip.cseq_method", "INVITE"),
        ("sip.via_branch", "z9hG4bK-8983-1-0"),
        ("sip.from_tag", "8983SIPpTag001"),
        ("sip.to_tag", None),
        ("sip.status_code", None),
        ("udp.srcport", None),
        ("http.request_method", None),
    ],
)
def test_real_packet_fields(
    sip_requests,
    field,
    expected,
):
    assert (
        get_packet_field(
            sip_requests[0],
            field,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("packet.number", 46),
        ("ip.src", BCF_IP),
        ("ip.dst", OSP_IP),
        ("sip.status_code", 200),
        ("sip.cseq", 1),
        ("sip.cseq_method", "INVITE"),
        ("sip.call_id", CALL_ID),
        ("sip.to_tag", "8979SIPpTag01"),
    ],
)
def test_real_response_fields(
    sip_responses,
    field,
    expected,
):
    assert (
        get_packet_field(
            sip_responses[0],
            field,
        )
        == expected
    )


def test_real_numeric_normalization(sip_requests):
    packet = sip_requests[0]

    assert isinstance(
        get_packet_field(packet, "packet.number"),
        int,
    )

    assert isinstance(
        get_packet_field(packet, "tcp.stream"),
        int,
    )

    timestamp = get_packet_field(
        packet,
        "packet.timestamp",
    )

    assert isinstance(timestamp, Decimal)

    assert timestamp == Decimal(str(packet.sniff_timestamp))


# ---------------------------------------------------------
# All static predicate operators
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "operator", "value", "expected"),
    [
        ("sip.method", "equals", "INVITE", [8, 80]),
        ("sip.method", "not_equals", "INVITE", [48, 117, 149]),
        ("sip.call_id", "contains", "@192.168", SIP_REQUEST_FRAMES),
        ("sip.method", "in", ["ACK", "BYE"], [48, 117, 149]),
        ("sip.method", "exists", True, SIP_REQUEST_FRAMES),
        ("sip.status_code", "exists", False, SIP_REQUEST_FRAMES),
        ("sip.to_tag", "exists", True, [48, 80, 117, 149]),
        ("sip.method", "matches", "^(ACK|BYE)$", [48, 117, 149]),
        ("sip.cseq", "greater_than", 1, [80, 117, 149]),
        ("sip.cseq", "greater_or_equal", 2, [80, 117, 149]),
        ("sip.cseq", "less_than", 2, [8, 48]),
        ("sip.cseq", "less_or_equal", 2, [8, 48, 80, 117]),
        ("sip.status_code", "not_equals", 200, []),
    ],
)
def test_real_static_predicates(
    collector,
    sip_requests,
    field,
    operator,
    value,
    expected,
):
    result = collector.filter_packets(
        sip_requests,
        [
            static(field, value, operator),
        ],
    )

    assert frame_numbers(result) == expected


# ---------------------------------------------------------
# All dynamic predicate operators
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "operator", "expected"),
    [
        ("sip.cseq", "equals", [80, 117]),
        ("sip.cseq", "not_equals", [8, 48, 149]),
        ("sip.call_id", "contains", SIP_REQUEST_FRAMES),
        ("sip.cseq", "greater_than", [149]),
        ("sip.cseq", "greater_or_equal", [80, 117, 149]),
        ("sip.cseq", "less_than", [8, 48]),
        ("sip.cseq", "less_or_equal", [8, 48, 80, 117]),
    ],
)
def test_real_dynamic_predicates(
    pcap_service,
    lab_config,
    field,
    operator,
    expected,
):
    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence(
                "source",
                [
                    static("packet.number", 80),
                ],
            ),
            evidence(
                "dependent",
                [
                    dynamic(
                        "source",
                        field,
                        operator=operator,
                    ),
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("source")) == [80]

    assert frame_numbers(service.resolve("dependent")) == expected


# ---------------------------------------------------------
# All packet selectors
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("selector", "index", "expected"),
    [
        ("first", None, 8),
        ("last", None, 149),
        ("earliest", None, 8),
        ("latest", None, 149),
        ("index", 2, 80),
        ("index", 99, None),
    ],
)
def test_real_packet_selection(
    sip_requests,
    selector,
    index,
    expected,
):
    # Reverse chronological ordering for chronological
    # selectors to distinguish them from first/last.
    packets = (
        list(reversed(sip_requests))
        if selector in {"earliest", "latest"}
        else sip_requests
    )

    operand = EvidenceOperand(
        evidence_id="source",
        extract="packet_field",
        field="packet.number",
        select=selector,
        index=index,
    )

    assert operand.resolve_value(packets) == expected


# ---------------------------------------------------------
# SIP correlation and recursive dependencies
# ---------------------------------------------------------


def test_real_sip_correlation(
    pcap_service,
    lab_config,
):
    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence(
                "ack",
                [
                    dynamic("response", "sip.call_id"),
                    dynamic("response", "sip.cseq"),
                    dynamic("response", "sip.from_tag"),
                    dynamic("response", "sip.to_tag"),
                    dynamic(
                        "response",
                        "packet.timestamp",
                        operator="greater_than",
                    ),
                ],
                sip_method="ACK",
            ),
            evidence(
                "response",
                [
                    dynamic("reinvite", "sip.call_id"),
                    dynamic("reinvite", "sip.via_branch"),
                    dynamic("reinvite", "sip.cseq"),
                    dynamic("reinvite", "sip.cseq_method"),
                ],
                reverse=True,
                sip_response_method="INVITE",
                response_status_code="200",
            ),
            evidence(
                "reinvite",
                [
                    static("sip.cseq", 2),
                ],
                sip_method="INVITE",
            ),
        ],
    )

    results = service.resolve_all()

    assert list(results) == [
        "ack",
        "response",
        "reinvite",
    ]

    assert frame_numbers(results["reinvite"]) == [80]
    assert frame_numbers(results["response"]) == [114]
    assert frame_numbers(results["ack"]) == [117]


def test_real_temporal_filtering(
    pcap_service,
    lab_config,
):
    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence(
                "invites",
                sip_method="INVITE",
            ),
            evidence(
                "between_invites",
                [
                    dynamic(
                        "invites",
                        "packet.timestamp",
                        operator="greater_than",
                        select="earliest",
                    ),
                    dynamic(
                        "invites",
                        "packet.timestamp",
                        operator="less_than",
                        select="latest",
                    ),
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("invites")) == [8, 80]

    assert frame_numbers(service.resolve("between_invites")) == [48]


# ---------------------------------------------------------
# HTTP correlation and actual field extraction
# ---------------------------------------------------------


def test_real_http_correlation(
    pcap_service,
    lab_config,
):
    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence(
                "request",
                [
                    static("tcp.srcport", 63214),
                    static("http.request_uri", "/LogEvents"),
                ],
                protocol="HTTP",
                http_request_method="POST",
            ),
            evidence(
                "response",
                [
                    dynamic(
                        "request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                    dynamic("request", "tcp.stream"),
                    dynamic(
                        "request",
                        "packet.timestamp",
                        operator="greater_than",
                    ),
                ],
                protocol="HTTP",
                reverse=True,
                response_status_code="201",
            ),
        ],
    )

    requests = service.resolve("request")
    responses = service.resolve("response")

    assert len(requests) == 1
    assert len(responses) == 1

    request = requests[0]
    response = responses[0]

    assert (
        get_packet_field(
            request,
            "http.request_method",
        )
        == "POST"
    )

    assert (
        get_packet_field(
            request,
            "http.request_uri",
        )
        == "/LogEvents"
    )

    assert (
        get_packet_field(
            request,
            "http.request_full_uri",
        )
        == "http://192.168.56.2:8080/LogEvents"
    )

    assert (
        get_packet_field(
            response,
            "http.response_code",
        )
        == 201
    )

    # Independent endpoint verification.
    assert (
        get_packet_field(
            response,
            "tcp.srcport",
        )
        == 8080
    )

    assert (
        get_packet_field(
            response,
            "tcp.dstport",
        )
        == 63214
    )

    assert (
        get_packet_field(
            response,
            "ip.src",
        )
        == LOG_IP
    )

    assert (
        get_packet_field(
            response,
            "ip.dst",
        )
        == BCF_IP
    )


# ---------------------------------------------------------
# Missing values and cache lifecycle
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("source_predicates", "operand"),
    [
        (
            [static("packet.number", 999)],
            dynamic("source", "sip.call_id"),
        ),
        (
            [static("packet.number", 8)],
            dynamic("source", "sip.to_tag"),
        ),
        (
            [],
            dynamic(
                "source",
                "sip.call_id",
                select="index",
                index=99,
            ),
        ),
        (
            [static("packet.number", 999)],
            dynamic(
                "source",
                "sip.call_id",
                operator="not_equals",
            ),
        ),
    ],
)
def test_real_missing_dynamic_values(
    pcap_service,
    lab_config,
    source_predicates,
    operand,
):
    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence("source", source_predicates),
            evidence("dependent", [operand]),
            evidence(
                "transitive",
                [
                    dynamic(
                        "dependent",
                        "sip.call_id",
                    ),
                ],
            ),
        ],
    )

    assert service.resolve("dependent") == []
    assert service.resolve("transitive") == []

    assert service.resolve("dependent") is service.resolve("dependent")


def test_real_cache_invalidation(
    pcap_service,
    lab_config,
):
    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence(
                "source",
                sip_method="INVITE",
            ),
            evidence(
                "dependent",
                [
                    dynamic("source", "sip.call_id"),
                ],
            ),
        ],
    )

    first = service.resolve_all()
    cached = service.resolve_all()

    assert first["source"] is cached["source"]
    assert first["dependent"] is cached["dependent"]

    service.clear_cache()

    refreshed = service.resolve_all()

    assert first["source"] is not refreshed["source"]
    assert first["dependent"] is not refreshed["dependent"]

    assert frame_numbers(refreshed["source"]) == [8, 80]

    assert frame_numbers(refreshed["dependent"]) == SIP_REQUEST_FRAMES


# ---------------------------------------------------------
# Conventional / Declarative parity
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        ("INVITE", [8, 80]),
        ("ACK", [48, 117]),
        ("BYE", [149]),
    ],
)
def test_real_conventional_declarative_parity(
    pcap_service,
    lab_config,
    method,
    expected,
):
    fetcher = PacketFetcher(pcap_service)

    fetcher.add_route(
        "osp_bcf",
        OSP_IP,
        BCF_IP,
    )

    conventional = fetcher.get_messages(
        route="osp_bcf",
        packet_type=PacketTypeEnum.SIP,
        message_method=[method],
        call_id=CALL_ID,
        src_port=5090,
        dst_port=5060,
    )

    service = build_service(
        pcap_service,
        lab_config,
        [
            evidence(
                "messages",
                [
                    static("sip.call_id", CALL_ID),
                ],
                sip_method=method,
            ),
        ],
    )

    declarative = service.resolve("messages")

    assert frame_numbers(conventional) == expected
    assert frame_numbers(declarative) == expected
