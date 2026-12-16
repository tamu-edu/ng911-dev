from types import SimpleNamespace

import pytest

from services.config.types.test_description import (
    EvidenceFilter,
    VariationReference,
)
from services.message_collector_service import MessageCollectorService
from services.pcap_service import PcapCaptureService
from services.test_services.declarative_evidence_service import (
    DeclarativeEvidenceService,
    EvidenceResolutionError,
)
from services.messages.evidence_operand import EvidenceOperand
from enums import PacketTypeEnum
from services.messages.packet_fetcher import PacketFetcher
from services.messages.packet_predicates import PacketPredicate
from services.test_services.declarative_parameter_service import (
    DeclarativeParameterService,
)
import yaml

from services.config.config_service import ConfigService
from services.config.schemas.config_schemas import (
    TEST_DESCRIPTION_SCHEMA,
)
from services.config.types.test_description import (
    TestDescription as TDModel,
)

SRC_IF = "IF_OSP_BCF"
DST_IF = "IF_BCF_OSP"

SRC_IP = "10.0.0.1"
DST_IP = "10.0.0.2"

PROXY_FORWARD_IP = "100.64.0.1"
PROXY_REVERSE_IP = "100.64.0.2"
FORWARDER_IP = "10.0.0.100"

PROXY_PORT = 15060


class Packet(SimpleNamespace):
    """
    Minimal packet representation supporting
    PyShark-style case-insensitive layer access.
    """

    def __getattr__(self, name):
        if name.lower() != name:
            return getattr(self, name.lower())

        raise AttributeError(name)


class LabConfigStub:

    def __init__(self):
        self.interfaces = {
            SRC_IF: SimpleNamespace(
                ip=SRC_IP,
                port_mapping=[],
            ),
            DST_IF: SimpleNamespace(
                ip=DST_IP,
                port_mapping=[],
            ),
            "PROXY_FORWARD": SimpleNamespace(
                ip=PROXY_FORWARD_IP,
                port_mapping=[SimpleNamespace(protocol="SIP", port=PROXY_PORT)],
            ),
            "PROXY_REVERSE": SimpleNamespace(
                ip=PROXY_REVERSE_IP,
                port_mapping=[SimpleNamespace(protocol="SIP", port=PROXY_PORT)],
            ),
        }

    def get_interfaces_data(self):
        return {
            name: {"ip": interface.ip} for name, interface in self.interfaces.items()
        }

    def get_if_by_name(self, name):
        return self.interfaces.get(name)


def make_packet(
    number,
    src,
    dst,
    src_port=5060,
    dst_port=5060,
    protocol="sip",
    **fields,
):
    return Packet(
        number=str(number),
        sniff_timestamp=str(number),
        frame_info=SimpleNamespace(time_epoch=str(number)),
        ip=SimpleNamespace(src=src, dst=dst),
        tcp=SimpleNamespace(
            srcport=str(src_port),
            dstport=str(dst_port),
        ),
        **{protocol: SimpleNamespace(**fields)},
    )


def frame_numbers(packets):
    return [int(packet.number) for packet in packets]


def make_evidence(evidence_id="evidence", **kwargs):
    return EvidenceFilter(
        id=evidence_id,
        message_type="stimulus",
        src_interface=SRC_IF,
        dst_interface=DST_IF,
        **kwargs,
    )


def make_evidence_service(pcap, lab, *filters):
    return DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=VariationReference(
            name="baseline",
            ref="baseline.yaml",
            filtering_options=list(filters),
        ),
    )


@pytest.fixture(params=[False, True], ids=["conformance", "interop"])
def capture_context(request):
    """
    Represents equivalent logical SIP communication
    in Conformance and Interoperability captures.
    """
    io_mode = request.param
    lab = LabConfigStub()

    if io_mode:
        packets = [
            make_packet(
                1,
                FORWARDER_IP,
                PROXY_FORWARD_IP,
                dst_port=PROXY_PORT,
                method="INVITE",
                call_id="call-a",
                msg_hdr="Call-ID: call-a",
                msg_body="Hello",
            ),
            make_packet(
                2,
                PROXY_FORWARD_IP,
                FORWARDER_IP,
                src_port=PROXY_PORT,
                status_code="200",
                cseq_method="INVITE",
                call_id="call-a",
            ),
            make_packet(
                3,
                FORWARDER_IP,
                PROXY_FORWARD_IP,
                dst_port=PROXY_PORT,
                method="ACK",
                call_id="call-a",
            ),
            make_packet(
                4,
                PROXY_REVERSE_IP,
                FORWARDER_IP,
                src_port=PROXY_PORT,
                method="BYE",
                call_id="call-b",
            ),
        ]

    else:
        packets = [
            make_packet(
                1,
                SRC_IP,
                DST_IP,
                method="INVITE",
                call_id="call-a",
                msg_hdr="Call-ID: call-a",
                msg_body="Hello",
            ),
            make_packet(
                2,
                DST_IP,
                SRC_IP,
                status_code="200",
                cseq_method="INVITE",
                call_id="call-a",
            ),
            make_packet(
                3,
                SRC_IP,
                DST_IP,
                method="ACK",
                call_id="call-a",
            ),
            make_packet(
                4,
                SRC_IP,
                DST_IP,
                method="BYE",
                call_id="call-b",
            ),
        ]

    conduits = SimpleNamespace(
        forward_conduits=[
            SimpleNamespace(
                from_if=SRC_IF,
                to_if=DST_IF,
                proxy_if="PROXY_FORWARD",
            ),
            SimpleNamespace(
                from_if=DST_IF,
                to_if=SRC_IF,
                proxy_if="PROXY_REVERSE",
            ),
        ]
    )

    pcap = PcapCaptureService(
        capture=packets,
        io_mode=io_mode,
        lab_config=lab,
        forward_conduit_config=conduits if io_mode else None,
    )

    return pcap, lab, io_mode


# ---------------------------------------------------------
# MessageCollectorService baseline
# ---------------------------------------------------------


def test_collector_requests(capture_context):
    pcap, lab, io_mode = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    expected = [1, 3] if io_mode else [1, 3, 4]

    assert frame_numbers(collector.get_requests(SRC_IF)) == expected


def test_collector_responses(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    assert frame_numbers(collector.get_responses(SRC_IF)) == [2]


def test_collector_get_all_ordering(capture_context):
    pcap, lab, io_mode = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    expected = [1, 2, 3] if io_mode else [1, 2, 3, 4]

    assert frame_numbers(collector.get_all(SRC_IF)) == expected


def test_collector_cache(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    first = collector.get_requests(SRC_IF)
    second = collector.get_requests(SRC_IF)

    assert first is second

    collector.clear_cache()

    refreshed = collector.get_requests(SRC_IF)

    assert refreshed is not first
    assert frame_numbers(refreshed) == frame_numbers(first)


# ---------------------------------------------------------
# DeclarativeEvidenceService baseline
# ---------------------------------------------------------


def test_declarative_logical_flow(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(packet_type="SIP"),
    )

    assert frame_numbers(service.resolve("evidence")) == [1, 3, 4]


def test_declarative_request(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="invite"),
    )

    assert frame_numbers(service.resolve("evidence")) == [1]


def test_declarative_reverse_conduit(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="BYE"),
    )

    assert frame_numbers(service.resolve("evidence")) == [4]


def test_declarative_response(capture_context):
    pcap, lab, _ = capture_context

    evidence = EvidenceFilter(
        id="response",
        message_type="output",
        src_interface=DST_IF,
        dst_interface=SRC_IF,
        sip_response_method="INVITE",
        response_status_code="200",
    )

    service = make_evidence_service(pcap, lab, evidence)

    assert frame_numbers(service.resolve("response")) == [2]


def test_declarative_header_filter(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(
            sip_method="INVITE",
            header_contains="Call-ID: call-a",
        ),
    )

    assert frame_numbers(service.resolve("evidence")) == [1]


def test_declarative_body_filter(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(
            sip_method="INVITE",
            body_contains="Hello",
        ),
    )

    assert frame_numbers(service.resolve("evidence")) == [1]


def test_declarative_missing_evidence(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="REGISTER"),
    )

    assert service.resolve("evidence") == []


def test_declarative_unknown_evidence(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="INVITE"),
    )

    with pytest.raises(EvidenceResolutionError):
        service.resolve("unknown")


def test_declarative_evidence_cache(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="INVITE"),
    )

    first = service.resolve("evidence")
    second = service.resolve("evidence")

    assert first is second

    service.clear_cache()

    refreshed = service.resolve("evidence")

    assert refreshed is not first
    assert frame_numbers(refreshed) == frame_numbers(first)


def test_legacy_request_status_compatibility(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(
            sip_method="INVITE",
            response_status_code="200",
        ),
    )

    with pytest.warns(UserWarning, match="response_status_code"):
        result = service.resolve("evidence")

    assert frame_numbers(result) == [1]


@pytest.fixture
def http_capture_context():
    lab = LabConfigStub()

    packets = [
        make_packet(
            1,
            SRC_IP,
            DST_IP,
            protocol="http",
            request_method="POST",
            request_uri="/lost",
            response_in="2",
            file_data="48:65:6c:6c:6f",
        ),
        make_packet(
            2,
            DST_IP,
            SRC_IP,
            protocol="http",
            response_code="200",
            request_in="1",
        ),
        make_packet(
            3,
            SRC_IP,
            DST_IP,
            protocol="http",
            request_method="GET",
            request_uri="/health",
            response_in="4",
        ),
        make_packet(
            4,
            DST_IP,
            SRC_IP,
            protocol="http",
            response_code="404",
            request_in="3",
        ),
    ]

    pcap = PcapCaptureService(
        capture=packets,
        io_mode=False,
        lab_config=lab,
        forward_conduit_config=None,
    )

    return pcap, lab


# ---------------------------------------------------------
# HTTP declarative filtering baseline
# ---------------------------------------------------------


def test_declarative_http_request(http_capture_context):
    pcap, lab = http_capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(http_request_method="post"),
    )

    assert frame_numbers(service.resolve("evidence")) == [1]


def test_declarative_http_response(http_capture_context):
    pcap, lab = http_capture_context

    evidence = EvidenceFilter(
        id="response",
        message_type="output",
        src_interface=DST_IF,
        dst_interface=SRC_IF,
        packet_type="HTTP",
        response_status_code="200",
    )

    service = make_evidence_service(pcap, lab, evidence)

    assert frame_numbers(service.resolve("response")) == [2]


def test_declarative_http_header(http_capture_context):
    pcap, lab = http_capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(
            http_request_method="POST",
            header_contains="/lost",
        ),
    )

    assert frame_numbers(service.resolve("evidence")) == [1]


def test_declarative_http_hex_body(http_capture_context):
    pcap, lab = http_capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(
            http_request_method="POST",
            body_contains="Hello",
        ),
    )

    assert frame_numbers(service.resolve("evidence")) == [1]


def test_declarative_http_missing_response(http_capture_context):
    pcap, lab = http_capture_context

    evidence = EvidenceFilter(
        id="response",
        message_type="output",
        src_interface=DST_IF,
        dst_interface=SRC_IF,
        packet_type="HTTP",
        response_status_code="500",
    )

    service = make_evidence_service(pcap, lab, evidence)

    assert service.resolve("response") == []


# ---------------------------------------------------------
# Conventional PacketFetcher baseline
# ---------------------------------------------------------


def test_packet_fetcher_call_id(capture_context):
    pcap, _, io_mode = capture_context

    if io_mode:
        pytest.skip("Conventional direct capture baseline")

    fetcher = PacketFetcher(pcap)
    fetcher.add_route("osp_bcf", SRC_IP, DST_IP)

    packets = fetcher.get_messages(
        route="osp_bcf",
        packet_type=PacketTypeEnum.SIP,
        call_id="call-a",
    )

    assert frame_numbers(packets) == [1, 3]


def test_packet_fetcher_first_with_timestamp(capture_context):
    pcap, _, io_mode = capture_context

    if io_mode:
        pytest.skip("Conventional direct capture baseline")

    fetcher = PacketFetcher(pcap)
    fetcher.add_route("osp_bcf", SRC_IP, DST_IP)

    packet, timestamp = fetcher.get_first(
        route="osp_bcf",
        packet_type=PacketTypeEnum.SIP,
        call_id="call-a",
        return_timestamp=True,
    )

    assert int(packet.number) == 1
    assert timestamp == "1"


def test_packet_fetcher_missing_call_id(capture_context):
    pcap, _, io_mode = capture_context

    if io_mode:
        pytest.skip("Conventional direct capture baseline")

    fetcher = PacketFetcher(pcap)
    fetcher.add_route("osp_bcf", SRC_IP, DST_IP)

    assert (
        fetcher.get_messages(
            route="osp_bcf",
            packet_type=PacketTypeEnum.SIP,
            call_id="unknown-call",
        )
        == []
    )


def test_packet_fetcher_http_url(http_capture_context):
    pcap, _ = http_capture_context

    fetcher = PacketFetcher(pcap)
    fetcher.add_route("osp_bcf", SRC_IP, DST_IP)

    packets = fetcher.get_messages(
        route="osp_bcf",
        packet_type=PacketTypeEnum.HTTP,
        url_contains="/health",
    )

    assert frame_numbers(packets) == [3]


def test_packet_fetcher_http_correlation(http_capture_context):
    pcap, _ = http_capture_context

    fetcher = PacketFetcher(pcap)
    fetcher.add_route("osp_bcf", SRC_IP, DST_IP)

    request = fetcher.get_first(
        route="osp_bcf",
        packet_type=PacketTypeEnum.HTTP,
        url_contains="/lost",
    )

    response = fetcher.get_http_response_for(
        route="bcf_osp",
        request=request,
    )

    assert response is not None
    assert int(response.number) == 2


def test_packet_fetcher_unknown_route(http_capture_context):
    pcap, _ = http_capture_context

    fetcher = PacketFetcher(pcap)

    with pytest.raises(ValueError, match="Unknown route"):
        fetcher.get_messages(route="unknown")


# ---------------------------------------------------------
# Deduplication and ordering baseline
# ---------------------------------------------------------


def test_declarative_frame_deduplication(capture_context):
    pcap, lab, _ = capture_context

    service = make_evidence_service(
        pcap,
        lab,
        make_evidence(packet_type="SIP"),
    )

    packets = service.resolve("evidence")

    assert frame_numbers(packets) == [1, 3, 4]

    assert len(packets) == len(set(frame_numbers(packets)))


def test_declarative_duplicate_frame_identity():
    first = SimpleNamespace(number="1")
    duplicate = SimpleNamespace(number="1")
    second = SimpleNamespace(number="2")

    packets = MessageCollectorService.unique_packets([first, duplicate, second])

    assert len(packets) == 2
    assert packets[0] is first
    assert packets[1] is second


def test_declarative_deduplication_without_frame_number():
    first = SimpleNamespace()
    second = SimpleNamespace()

    packets = MessageCollectorService.unique_packets([first, first, second])

    assert len(packets) == 2
    assert packets[0] is first
    assert packets[1] is second


def test_declarative_deduplication_preserves_input_order():
    packets = [
        SimpleNamespace(number="5"),
        SimpleNamespace(number="2"),
        SimpleNamespace(number="3"),
        SimpleNamespace(number="2"),
    ]

    result = MessageCollectorService.unique_packets(packets)

    assert frame_numbers(result) == [5, 2, 3]


# ---------------------------------------------------------
# Existing evidence parameter extraction baseline
# ---------------------------------------------------------


def test_parameter_first(capture_context):
    pcap, lab, _ = capture_context

    evidence_service = make_evidence_service(
        pcap,
        lab,
        make_evidence(packet_type="SIP"),
    )

    service = DeclarativeParameterService(
        evidence_service=evidence_service,
        lab_config=lab,
    )

    result = service.prepare(
        parameters={
            "packet": {
                "$evidence": "evidence",
                "extract": "first",
            }
        },
        evidence_ids=["evidence"],
    )

    assert int(result["packet"].number) == 1


def test_parameter_sip_field(capture_context):
    pcap, lab, _ = capture_context

    evidence_service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="INVITE"),
    )

    service = DeclarativeParameterService(
        evidence_service=evidence_service,
        lab_config=lab,
    )

    result = service.prepare(
        parameters={
            "call_id": {
                "$evidence": "evidence",
                "extract": "sip_field",
                "field": "call_id",
            }
        },
        evidence_ids=["evidence"],
    )

    assert result["call_id"] == "call-a"


def test_parameter_collection_extractions(capture_context):
    pcap, lab, _ = capture_context

    evidence_service = make_evidence_service(
        pcap,
        lab,
        make_evidence(packet_type="SIP"),
    )

    service = DeclarativeParameterService(
        evidence_service=evidence_service,
        lab_config=lab,
    )

    result = service.prepare(
        parameters={
            "packets": {
                "$evidence": "evidence",
                "extract": "packets",
            },
            "count": {
                "$evidence": "evidence",
                "extract": "count",
            },
            "exists": {
                "$evidence": "evidence",
                "extract": "exists",
            },
        },
        evidence_ids=["evidence"],
    )

    assert frame_numbers(result["packets"]) == [1, 3, 4]
    assert result["count"] == 3
    assert result["exists"] is True


def test_parameter_missing_evidence(capture_context):
    pcap, lab, _ = capture_context

    evidence_service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="REGISTER"),
    )

    service = DeclarativeParameterService(
        evidence_service=evidence_service,
        lab_config=lab,
    )

    result = service.prepare(
        parameters={
            "packet": {
                "$evidence": "evidence",
                "extract": "first",
            },
            "call_id": {
                "$evidence": "evidence",
                "extract": "sip_field",
                "field": "call_id",
            },
            "count": {
                "$evidence": "evidence",
                "extract": "count",
            },
            "exists": {
                "$evidence": "evidence",
                "extract": "exists",
            },
        },
        evidence_ids=["evidence"],
    )

    assert result["packet"] is None
    assert result["call_id"] is None
    assert result["count"] == 0
    assert result["exists"] is False


def test_parameter_undeclared_evidence(capture_context):
    pcap, lab, _ = capture_context

    evidence_service = make_evidence_service(
        pcap,
        lab,
        make_evidence(sip_method="INVITE"),
    )

    service = DeclarativeParameterService(
        evidence_service=evidence_service,
        lab_config=lab,
    )

    with pytest.raises(ValueError, match="undeclared evidence"):
        service.prepare(
            parameters={
                "packet": {
                    "$evidence": "evidence",
                    "extract": "first",
                }
            },
            evidence_ids=[],
        )


# ---------------------------------------------------------
# M1.2 - Centralized directional packet collection
# ---------------------------------------------------------


def test_collector_directional_packets(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF, DST_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    packets = collector.get_directional_packets(
        src_interface=SRC_IF,
        dst_interface=DST_IF,
    )

    assert frame_numbers(packets) == [1, 3, 4]


def test_collector_reverse_directional_packets(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF, DST_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    packets = collector.get_directional_packets(
        src_interface=DST_IF,
        dst_interface=SRC_IF,
    )

    assert frame_numbers(packets) == [2]


def test_collector_directional_ordering(
    capture_context,
    monkeypatch,
):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF, DST_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    first = SimpleNamespace(number="5")
    second = SimpleNamespace(number="2")
    duplicate = SimpleNamespace(number="5")
    third = SimpleNamespace(number="3")

    monkeypatch.setattr(
        collector,
        "get_requests",
        lambda _: [first, second],
    )

    monkeypatch.setattr(
        collector,
        "get_responses",
        lambda _: [duplicate, third],
    )

    packets = collector.get_directional_packets(
        src_interface=SRC_IF,
        dst_interface=DST_IF,
    )

    assert frame_numbers(packets) == [5, 2, 3]
    assert packets[0] is first


def test_collector_unique_packets():
    first = SimpleNamespace(number="1")
    duplicate = SimpleNamespace(number="1")
    second = SimpleNamespace(number="2")

    packets = MessageCollectorService.unique_packets([first, duplicate, second])

    assert len(packets) == 2
    assert packets[0] is first
    assert packets[1] is second


def test_collector_unique_packets_without_frame_number():
    first = SimpleNamespace()
    second = SimpleNamespace()

    packets = MessageCollectorService.unique_packets([first, first, second])

    assert len(packets) == 2
    assert packets[0] is first
    assert packets[1] is second


# ---------------------------------------------------------
# M1.3 - PacketFetcher filtering capabilities reuse
# ---------------------------------------------------------


def test_collector_filter_sip_call_id(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF, DST_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    packets = collector.get_directional_packets(
        src_interface=SRC_IF,
        dst_interface=DST_IF,
    )

    result = collector.filter_sip_packets(
        packets,
        call_id="call-a",
    )

    assert frame_numbers(result) == [1, 3]

    # Original collection remains unchanged.
    assert frame_numbers(packets) == [1, 3, 4]


def test_collector_filter_sip_unknown_call_id(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF, DST_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    packets = collector.get_directional_packets(
        src_interface=SRC_IF,
        dst_interface=DST_IF,
    )

    assert (
        collector.filter_sip_packets(
            packets,
            call_id="unknown-call",
        )
        == []
    )


def test_collector_filter_sip_combined_identifiers():
    packets = [
        make_packet(
            1,
            SRC_IP,
            DST_IP,
            call_id="call-a",
            via_branch="branch-a",
            status_code="200",
            cseq_method="INVITE",
        ),
        make_packet(
            2,
            SRC_IP,
            DST_IP,
            call_id="call-a",
            via_branch="branch-b",
            status_code="200",
            cseq_method="INVITE",
        ),
        make_packet(
            3,
            SRC_IP,
            DST_IP,
            call_id="call-a",
            via_branch="branch-a",
            status_code="486",
            cseq_method="INVITE",
        ),
        make_packet(
            4,
            SRC_IP,
            DST_IP,
            call_id="call-a",
            via_branch="branch-a",
            status_code="200",
            cseq_method="BYE",
        ),
    ]

    result = MessageCollectorService.filter_sip_packets(
        packets,
        call_id="call-a",
        branch="branch-a",
        status_code="200",
        cseq_method="invite",
    )

    assert frame_numbers(result) == [1]


def test_collector_filter_http_url(http_capture_context):
    pcap, lab = http_capture_context

    collector = MessageCollectorService(
        interfaces=[SRC_IF, DST_IF],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["HTTP"],
    )

    packets = collector.get_directional_packets(
        src_interface=SRC_IF,
        dst_interface=DST_IF,
    )

    result = collector.filter_http_packets(
        packets,
        url_contains="/health",
    )

    assert frame_numbers(result) == [3]
    assert frame_numbers(packets) == [1, 3]


def test_collector_filter_http_full_uri():
    packets = [
        make_packet(
            1,
            SRC_IP,
            DST_IP,
            protocol="http",
            request_full_uri="https://example.org/lost",
        ),
        make_packet(
            2,
            SRC_IP,
            DST_IP,
            protocol="http",
            request_uri="/health",
        ),
        make_packet(
            3,
            SRC_IP,
            DST_IP,
            protocol="http",
            response_code="200",
        ),
    ]

    result = MessageCollectorService.filter_http_packets(
        packets,
        url_contains="/lost",
    )

    assert frame_numbers(result) == [1]


def test_collector_filter_without_identifiers():
    packets = [
        make_packet(
            1,
            SRC_IP,
            DST_IP,
            method="INVITE",
        ),
        make_packet(
            2,
            SRC_IP,
            DST_IP,
            protocol="http",
            request_method="POST",
        ),
    ]

    assert MessageCollectorService.filter_sip_packets(packets) == packets

    assert MessageCollectorService.filter_http_packets(packets) == packets


def test_predicates_on_directional_packets(capture_context):
    pcap, lab, _ = capture_context

    collector = MessageCollectorService(
        interfaces=["IF_OSP_BCF", "IF_BCF_OSP"],
        pcap_service=pcap,
        lab_config=lab,
        packet_type=["SIP"],
    )

    packets = collector.get_directional_packets(
        src_interface="IF_OSP_BCF",
        dst_interface="IF_BCF_OSP",
    )

    result = collector.filter_packets(
        packets,
        [
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    assert frame_numbers(result) == [1, 3]


# ---------------------------------------------------------
# M1.7 - Declarative predicate runtime integration
# ---------------------------------------------------------


def make_predicate_evidence_service(
    capture_context,
    **kwargs,
):
    pcap, lab, _ = capture_context

    evidence = EvidenceFilter(
        **{
            "id": "filtered_evidence",
            "message_type": "stimulus",
            "src_interface": SRC_IF,
            "dst_interface": DST_IF,
            "packet_type": "SIP",
            **kwargs,
        }
    )

    variation = VariationReference(
        name="VAR_FILTERING",
        ref="VAR_FILTERING.yaml",
        filtering_options=[evidence],
    )

    return DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )


def test_declarative_static_predicates(capture_context):
    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    result = service.resolve("filtered_evidence")

    assert frame_numbers(result) == [1, 3]


def test_declarative_multiple_predicates(capture_context):
    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            ),
            PacketPredicate(
                field="packet.number",
                operator="greater_than",
                value=1,
            ),
        ],
    )

    result = service.resolve("filtered_evidence")

    assert frame_numbers(result) == [3]


def test_declarative_legacy_and_generic_selectors(
    capture_context,
):
    service = make_predicate_evidence_service(
        capture_context,
        sip_method="INVITE",
        predicates=[
            PacketPredicate(
                field="packet.number",
                operator="equals",
                value=1,
            )
        ],
    )

    result = service.resolve("filtered_evidence")

    assert frame_numbers(result) == [1]


def test_declarative_predicates_do_not_override_legacy_selectors(
    capture_context,
):
    service = make_predicate_evidence_service(
        capture_context,
        sip_method="INVITE",
        predicates=[
            PacketPredicate(
                field="sip.method",
                operator="equals",
                value="BYE",
            )
        ],
    )

    assert service.resolve("filtered_evidence") == []


def test_declarative_no_predicate_matches(capture_context):
    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="unknown-call",
            )
        ],
    )

    assert service.resolve("filtered_evidence") == []


def test_declarative_empty_predicates_preserve_legacy_behavior(
    capture_context,
):
    legacy_service = make_predicate_evidence_service(
        capture_context,
    )

    predicate_service = make_predicate_evidence_service(
        capture_context,
        predicates=[],
    )

    assert frame_numbers(legacy_service.resolve("filtered_evidence")) == frame_numbers(
        predicate_service.resolve("filtered_evidence")
    )


def test_declarative_predicate_cache(capture_context):
    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    first = service.resolve("filtered_evidence")
    second = service.resolve("filtered_evidence")

    assert frame_numbers(first) == [1, 3]
    assert second is first


def test_declarative_predicate_clear_cache(capture_context):
    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    first = service.resolve("filtered_evidence")

    service.clear_cache()

    second = service.resolve("filtered_evidence")

    assert frame_numbers(first) == [1, 3]
    assert frame_numbers(second) == [1, 3]
    assert second is not first


def test_declarative_invalid_predicate(capture_context):
    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="unknown.field",
                operator="equals",
                value="invalid",
            )
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="filtered_evidence",
    ):
        service.resolve("filtered_evidence")


def test_declarative_invalid_predicate_without_legacy_matches(
    capture_context,
):
    service = make_predicate_evidence_service(
        capture_context,
        sip_method="NONEXISTENT",
        predicates=[
            PacketPredicate(
                field="unknown.field",
                operator="equals",
                value="invalid",
            )
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="filtered_evidence",
    ):
        service.resolve("filtered_evidence")


def test_declarative_uses_directional_collection(
    capture_context,
    monkeypatch,
):
    service = make_predicate_evidence_service(
        capture_context,
    )

    original = MessageCollectorService.get_directional_packets

    calls = []

    def tracked_collection(
        self,
        src_interface,
        dst_interface,
    ):
        calls.append((src_interface, dst_interface))

        return original(
            self,
            src_interface,
            dst_interface,
        )

    monkeypatch.setattr(
        MessageCollectorService,
        "get_directional_packets",
        tracked_collection,
    )

    result = service.resolve("filtered_evidence")

    assert frame_numbers(result) == [1, 3, 4]
    assert calls == [(SRC_IF, DST_IF)]


def test_declarative_http_predicates(http_capture_context):
    pcap, lab = http_capture_context

    variation = VariationReference(
        name="VAR_HTTP_FILTERING",
        ref="VAR_HTTP_FILTERING.yaml",
        filtering_options=[
            EvidenceFilter(
                id="health_request",
                message_type="stimulus",
                src_interface=SRC_IF,
                dst_interface=DST_IF,
                packet_type="HTTP",
                predicates=[
                    PacketPredicate(
                        field="http.request_uri",
                        operator="contains",
                        value="/health",
                    )
                ],
            )
        ],
    )

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )

    assert frame_numbers(service.resolve("health_request")) == [3]


# ---------------------------------------------------------
# M1.8 - Static filtering regression verification
# ---------------------------------------------------------


def test_static_predicate_yaml_to_evidence(
    capture_context,
    tmp_path,
):
    pcap, lab, _ = capture_context

    td_yaml = """
test_id: FILTERING_REGRESSION
definitions: {}

variations:
  - name: VAR_001
    ref: VAR_001.yaml
    filtering_options:
      - id: legacy
        message_type: stimulus
        src_interface: IF_OSP_BCF
        dst_interface: IF_BCF_OSP
        packet_type: SIP

      - id: filtered
        message_type: stimulus
        src_interface: IF_OSP_BCF
        dst_interface: IF_BCF_OSP
        packet_type: SIP
        predicates:
          - field: sip.call_id
            operator: equals
            value: call-a

      - id: selected
        message_type: stimulus
        src_interface: IF_OSP_BCF
        dst_interface: IF_BCF_OSP
        packet_type: SIP
        predicates:
          - field: sip.call_id
            operator: equals
            value: call-a

          - field: packet.number
            operator: greater_than
            value: 1

      - id: no_match
        message_type: stimulus
        src_interface: IF_OSP_BCF
        dst_interface: IF_BCF_OSP
        packet_type: SIP
        predicates:
          - field: sip.call_id
            operator: equals
            value: nonexistent-call

requirements:
  - name: RQ_001
    variations:
      - VAR_001
    checks: []
"""

    td_path = tmp_path / "TD.yaml"
    td_path.write_text(td_yaml, encoding="utf-8")

    raw_td = ConfigService.parse_config_file(str(td_path))

    ConfigService._ConfigService__validate_declarative_schema(
        data=raw_td,
        schema=TEST_DESCRIPTION_SCHEMA,
        context=str(td_path),
    )

    description = TDModel.from_dict(raw_td)
    description.validate()

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=description.variations[0],
    )

    resolved = service.resolve_all()

    assert frame_numbers(resolved["legacy"]) == [1, 3, 4]
    assert frame_numbers(resolved["filtered"]) == [1, 3]
    assert frame_numbers(resolved["selected"]) == [3]
    assert resolved["no_match"] == []


def test_shared_collector_cache_across_evidence(
    capture_context,
    monkeypatch,
):
    pcap, lab, _ = capture_context

    calls = []
    original = pcap.get_messages_by_config

    def tracked_collection(*args, **kwargs):
        calls.append((args, kwargs))

        return original(*args, **kwargs)

    monkeypatch.setattr(
        pcap,
        "get_messages_by_config",
        tracked_collection,
    )

    variation = VariationReference(
        name="VAR_CACHE",
        ref="VAR_CACHE.yaml",
        filtering_options=[
            EvidenceFilter(
                id="all_packets",
                message_type="stimulus",
                src_interface=SRC_IF,
                dst_interface=DST_IF,
                packet_type="SIP",
            ),
            EvidenceFilter(
                id="call_a",
                message_type="stimulus",
                src_interface=SRC_IF,
                dst_interface=DST_IF,
                packet_type="SIP",
                predicates=[
                    PacketPredicate(
                        field="sip.call_id",
                        operator="equals",
                        value="call-a",
                    )
                ],
            ),
            EvidenceFilter(
                id="no_match",
                message_type="stimulus",
                src_interface=SRC_IF,
                dst_interface=DST_IF,
                packet_type="SIP",
                predicates=[
                    PacketPredicate(
                        field="sip.call_id",
                        operator="equals",
                        value="unknown-call",
                    )
                ],
            ),
        ],
    )

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )

    all_packets = service.resolve("all_packets")

    initial_calls = len(calls)

    assert initial_calls > 0

    filtered = service.resolve("call_a")
    missing = service.resolve("no_match")

    assert frame_numbers(all_packets) == [1, 3, 4]
    assert frame_numbers(filtered) == [1, 3]
    assert missing == []

    # Different evidence definitions reuse collected packets.
    assert len(calls) == initial_calls

    # Empty evidence is also cached.
    assert service.resolve("no_match") is missing

    # Filtering does not mutate the original collection.
    assert frame_numbers(all_packets) == [1, 3, 4]


def test_shared_collector_reverse_direction(
    capture_context,
    monkeypatch,
):
    pcap, lab, _ = capture_context

    calls = []
    original = pcap.get_messages_by_config

    def tracked_collection(*args, **kwargs):
        calls.append((args, kwargs))

        return original(*args, **kwargs)

    monkeypatch.setattr(
        pcap,
        "get_messages_by_config",
        tracked_collection,
    )

    variation = VariationReference(
        name="VAR_DIRECTIONS",
        ref="VAR_DIRECTIONS.yaml",
        filtering_options=[
            EvidenceFilter(
                id="forward",
                message_type="stimulus",
                src_interface=SRC_IF,
                dst_interface=DST_IF,
                packet_type="SIP",
            ),
            EvidenceFilter(
                id="reverse",
                message_type="response",
                src_interface=DST_IF,
                dst_interface=SRC_IF,
                packet_type="SIP",
            ),
        ],
    )

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )

    forward = service.resolve("forward")

    initial_calls = len(calls)

    reverse = service.resolve("reverse")

    assert frame_numbers(forward) == [1, 3, 4]
    assert frame_numbers(reverse) == [2]

    assert len(calls) == initial_calls


def test_shared_collector_cache_invalidation(
    capture_context,
    monkeypatch,
):
    pcap, _, _ = capture_context

    calls = []
    original = pcap.get_messages_by_config

    def tracked_collection(*args, **kwargs):
        calls.append((args, kwargs))

        return original(*args, **kwargs)

    monkeypatch.setattr(
        pcap,
        "get_messages_by_config",
        tracked_collection,
    )

    service = make_predicate_evidence_service(
        capture_context,
        predicates=[
            PacketPredicate(
                field="sip.call_id",
                operator="equals",
                value="call-a",
            )
        ],
    )

    first = service.resolve("filtered_evidence")

    initial_calls = len(calls)

    assert initial_calls > 0

    service.clear_cache()

    second = service.resolve("filtered_evidence")

    assert len(calls) > initial_calls

    assert frame_numbers(first) == [1, 3]
    assert frame_numbers(second) == [1, 3]

    assert first is not second


def make_isolation_context():
    interfaces = {
        "IF_OSP_BCF": {"ip": "10.0.0.1"},
        "IF_BCF_OSP": {"ip": "10.0.0.2"},
        "IF_BCF_ESRP": {"ip": "10.0.0.3"},
        "IF_ESRP_BCF": {"ip": "10.0.0.4"},
    }

    sip_packet = SimpleNamespace(
        number="1",
        sip=SimpleNamespace(
            method="INVITE",
            call_id="call-a",
        ),
    )

    http_packet = SimpleNamespace(
        number="2",
        http=SimpleNamespace(
            request_method="POST",
            request_uri="/lost",
        ),
    )

    second_sip_packet = SimpleNamespace(
        number="3",
        sip=SimpleNamespace(
            method="INVITE",
            call_id="call-b",
        ),
    )

    packets_by_route = {
        ("10.0.0.1", "10.0.0.2", "SIP"): [sip_packet],
        ("10.0.0.1", "10.0.0.2", "HTTP"): [http_packet],
        ("10.0.0.3", "10.0.0.4", "SIP"): [second_sip_packet],
    }

    calls = []

    def collect(config):
        packet_type = config.packet_type[0]

        protocol = str(getattr(packet_type, "value", packet_type)).upper()

        key = (
            config.src_ip,
            config.dst_ip,
            protocol,
        )

        calls.append(key)

        return list(packets_by_route.get(key, []))

    pcap = SimpleNamespace(
        capture=object(),
        get_messages_by_config=collect,
    )

    lab = SimpleNamespace(
        get_interfaces_data=lambda: interfaces,
    )

    return pcap, lab, calls


def test_collector_cache_protocol_isolation():
    pcap, lab, calls = make_isolation_context()

    variation = VariationReference(
        name="VAR_PROTOCOLS",
        ref="VAR_PROTOCOLS.yaml",
        filtering_options=[
            EvidenceFilter(
                id="sip",
                message_type="stimulus",
                src_interface="IF_OSP_BCF",
                dst_interface="IF_BCF_OSP",
                packet_type="SIP",
            ),
            EvidenceFilter(
                id="http",
                message_type="stimulus",
                src_interface="IF_OSP_BCF",
                dst_interface="IF_BCF_OSP",
                packet_type="HTTP",
            ),
        ],
    )

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )

    assert frame_numbers(service.resolve("sip")) == [1]

    assert frame_numbers(service.resolve("http")) == [2]

    assert {call[2] for call in calls} == {
        "SIP",
        "HTTP",
    }

    initial_calls = len(calls)

    assert frame_numbers(service.resolve("sip")) == [1]

    assert frame_numbers(service.resolve("http")) == [2]

    assert len(calls) == initial_calls


def test_collector_cache_interface_isolation():
    pcap, lab, calls = make_isolation_context()

    variation = VariationReference(
        name="VAR_INTERFACES",
        ref="VAR_INTERFACES.yaml",
        filtering_options=[
            EvidenceFilter(
                id="osp_bcf",
                message_type="stimulus",
                src_interface="IF_OSP_BCF",
                dst_interface="IF_BCF_OSP",
                packet_type="SIP",
            ),
            EvidenceFilter(
                id="bcf_esrp",
                message_type="stimulus",
                src_interface="IF_BCF_ESRP",
                dst_interface="IF_ESRP_BCF",
                packet_type="SIP",
            ),
        ],
    )

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )

    assert frame_numbers(service.resolve("osp_bcf")) == [1]

    initial_calls = len(calls)

    assert frame_numbers(service.resolve("bcf_esrp")) == [3]

    assert len(calls) > initial_calls

    final_calls = len(calls)

    assert frame_numbers(service.resolve("osp_bcf")) == [1]

    assert frame_numbers(service.resolve("bcf_esrp")) == [3]

    assert len(calls) == final_calls


# ---------------------------------------------------------
# M2.4 - Recursive evidence resolution
# ---------------------------------------------------------


def make_dynamic_predicate(
    evidence_id,
    field="sip.call_id",
    source_field=None,
    operator="equals",
):
    return PacketPredicate(
        field=field,
        operator=operator,
        value=EvidenceOperand(
            evidence_id=evidence_id,
            extract="packet_field",
            field=source_field or field,
        ),
    )


def make_dynamic_evidence(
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


def make_dynamic_evidence_service(
    capture_context,
    evidence_definitions,
):
    pcap, lab, _ = capture_context

    variation = VariationReference(
        name="VAR_DYNAMIC_FILTERING",
        ref="VAR_DYNAMIC_FILTERING.yaml",
        filtering_options=evidence_definitions,
    )

    return DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=variation,
    )


def make_source_evidence():
    return make_dynamic_evidence(
        "source",
        predicates=[
            PacketPredicate(
                field="packet.number",
                operator="equals",
                value=1,
            )
        ],
    )


def test_dynamic_evidence_resolution(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == [1, 3]

    assert frame_numbers(service.resolve("source")) == [1]


def test_dynamic_forward_reference(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
            make_source_evidence(),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == [1, 3]


def test_dynamic_transitive_dependencies(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "third",
                predicates=[make_dynamic_predicate("second")],
            ),
            make_dynamic_evidence(
                "second",
                predicates=[
                    make_dynamic_predicate("source"),
                    PacketPredicate(
                        field="packet.number",
                        operator="greater_than",
                        value=1,
                    ),
                ],
            ),
            make_source_evidence(),
        ],
    )

    assert frame_numbers(service.resolve("third")) == [1, 3]

    assert frame_numbers(service.resolve("second")) == [3]

    assert frame_numbers(service.resolve("source")) == [1]


def test_dynamic_multiple_dependencies(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "boundary",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="equals",
                        value=3,
                    )
                ],
            ),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate("source"),
                    make_dynamic_predicate(
                        "boundary",
                        field="packet.number",
                    ),
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == [3]


def test_dynamic_numeric_operand(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate(
                        "source",
                        field="packet.number",
                        operator="greater_than",
                    )
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == [3, 4]


def test_dynamic_mixed_predicates(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate("source"),
                    PacketPredicate(
                        field="packet.number",
                        operator="greater_than",
                        value=1,
                    ),
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == [3]


def test_dynamic_first_packet_selection(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence("source"),
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    assert frame_numbers(service.resolve("source")) == [1, 3, 4]

    assert frame_numbers(service.resolve("dependent")) == [1, 3]


def test_dynamic_evidence_cache(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    first = service.resolve("dependent")
    second = service.resolve("dependent")

    assert first is second

    source_first = service.resolve("source")
    source_second = service.resolve("source")

    assert source_first is source_second


def test_dynamic_shared_dependency_cache(
    capture_context,
    monkeypatch,
):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "left",
                predicates=[make_dynamic_predicate("source")],
            ),
            make_dynamic_evidence(
                "right",
                predicates=[make_dynamic_predicate("source")],
            ),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate("left"),
                    make_dynamic_predicate("right"),
                ],
            ),
        ],
    )

    original = service._resolve_uncached
    calls = []

    def tracked_resolution(evidence_id):
        calls.append(evidence_id)

        return original(evidence_id)

    monkeypatch.setattr(
        service,
        "_resolve_uncached",
        tracked_resolution,
    )

    assert frame_numbers(service.resolve("dependent")) == [1, 3]

    assert calls == [
        "dependent",
        "left",
        "source",
        "right",
    ]

    service.resolve_all()

    assert len(calls) == 4


def test_dynamic_cache_invalidation(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    first = service.resolve("dependent")
    source_first = service.resolve("source")

    service.clear_cache()

    second = service.resolve("dependent")
    source_second = service.resolve("source")

    assert frame_numbers(first) == [1, 3]
    assert frame_numbers(second) == [1, 3]

    assert first is not second
    assert source_first is not source_second


def test_dynamic_configuration_preserved(capture_context):
    predicate = make_dynamic_predicate("source")
    original = predicate.to_dict()

    dependent = make_dynamic_evidence(
        "dependent",
        predicates=[predicate],
    )

    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            dependent,
        ],
    )

    service.resolve("dependent")

    assert dependent.predicates[0] is predicate

    assert isinstance(
        predicate.value,
        EvidenceOperand,
    )

    assert predicate.to_dict() == original


def test_dynamic_resolve_all_preserves_order(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
            make_source_evidence(),
        ],
    )

    result = service.resolve_all()

    assert list(result) == [
        "dependent",
        "source",
    ]

    assert frame_numbers(result["dependent"]) == [1, 3]
    assert frame_numbers(result["source"]) == [1]


def test_dynamic_missing_source_evidence(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "source",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="equals",
                        value=999,
                    )
                ],
            ),
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    assert service.resolve("source") == []
    assert service.resolve("dependent") == []


def test_dynamic_missing_source_field(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate(
                        "source",
                        field="sip.status_code",
                    )
                ],
            ),
        ],
    )

    # Source is an INVITE request, without a response code.
    assert frame_numbers(service.resolve("source")) == [1]

    assert service.resolve("dependent") == []


def test_dynamic_missing_value_not_equals(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "source",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="equals",
                        value=999,
                    )
                ],
            ),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate(
                        "source",
                        operator="not_equals",
                    )
                ],
            ),
        ],
    )

    assert service.resolve("dependent") == []


def test_dynamic_missing_value_cache(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "source",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="equals",
                        value=999,
                    )
                ],
            ),
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    first = service.resolve("dependent")
    second = service.resolve("dependent")

    assert first == []
    assert first is second


def test_dynamic_unknown_evidence_dependency(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "dependent",
                predicates=[make_dynamic_predicate("unknown")],
            ),
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="Unknown evidence ID",
    ):
        service.resolve("dependent")


def test_dynamic_runtime_self_reference(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "source",
                predicates=[make_dynamic_predicate("source")],
            ),
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="Circular evidence dependency",
    ) as exc:
        service.resolve("source")

    assert "source -> source" in str(exc.value)


def test_dynamic_runtime_cycle(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "a",
                predicates=[make_dynamic_predicate("b")],
            ),
            make_dynamic_evidence(
                "b",
                predicates=[make_dynamic_predicate("c")],
            ),
            make_dynamic_evidence(
                "c",
                predicates=[make_dynamic_predicate("a")],
            ),
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="Circular evidence dependency",
    ) as exc:
        service.resolve("a")

    assert "a -> b -> c -> a" in str(exc.value)


def test_dynamic_resolution_state_cleanup(capture_context):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_source_evidence(),
            make_dynamic_evidence(
                "invalid",
                predicates=[make_dynamic_predicate("unknown")],
            ),
        ],
    )

    for _ in range(2):
        with pytest.raises(
            EvidenceResolutionError,
            match="Unknown evidence ID",
        ):
            service.resolve("invalid")

    # Failed resolution must not affect independent evidence.
    assert frame_numbers(service.resolve("source")) == [1]


def test_invalid_predicate_not_hidden_by_missing_source(
    capture_context,
):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence(
                "source",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="equals",
                        value=999,
                    )
                ],
            ),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    make_dynamic_predicate("source"),
                    PacketPredicate(
                        field="unknown.field",
                        operator="equals",
                        value="invalid",
                    ),
                ],
            ),
        ],
    )

    with pytest.raises(
        EvidenceResolutionError,
        match="Unsupported packet field",
    ):
        service.resolve("dependent")


# ---------------------------------------------------------
# M2.5 - Dynamic selection and temporal filtering
# ---------------------------------------------------------


@pytest.mark.parametrize(
    ("selector", "index", "expected"),
    [
        ("first", None, [1]),
        ("last", None, [4]),
        ("index", 0, [1]),
        ("index", 1, [3]),
        ("index", 2, [4]),
        ("index", 99, []),
    ],
)
def test_dynamic_runtime_packet_selection(
    capture_context,
    selector,
    index,
    expected,
):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence("source"),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="equals",
                        value=EvidenceOperand(
                            evidence_id="source",
                            extract="packet_field",
                            field="packet.number",
                            select=selector,
                            index=index,
                        ),
                    )
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == expected

    # Source evidence ordering remains unchanged.
    assert frame_numbers(service.resolve("source")) == [1, 3, 4]


def test_dynamic_selection_missing_does_not_widen_filter(
    capture_context,
):
    service = make_dynamic_evidence_service(
        capture_context,
        [
            make_dynamic_evidence("source"),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    PacketPredicate(
                        field="packet.number",
                        operator="not_equals",
                        value=EvidenceOperand(
                            evidence_id="source",
                            extract="packet_field",
                            field="packet.number",
                            select="index",
                            index=99,
                        ),
                    )
                ],
            ),
        ],
    )

    assert service.resolve("dependent") == []


@pytest.mark.parametrize(
    ("selector", "operator", "expected"),
    [
        ("first", "equals", [5]),
        ("last", "equals", [3]),
        ("earliest", "equals", [2]),
        ("latest", "equals", [5]),
        ("earliest", "greater_than", [5, 3]),
        ("latest", "less_than", [2, 3]),
        ("earliest", "greater_or_equal", [5, 2, 3]),
        ("latest", "less_or_equal", [5, 2, 3]),
    ],
)
def test_dynamic_temporal_filtering(
    selector,
    operator,
    expected,
    monkeypatch,
):
    pcap, lab, _ = make_isolation_context()

    packets = [
        SimpleNamespace(
            number="5",
            sniff_timestamp="100.000000003",
            sip=SimpleNamespace(call_id="call-a"),
        ),
        SimpleNamespace(
            number="2",
            sniff_timestamp="100.000000001",
            sip=SimpleNamespace(call_id="call-a"),
        ),
        SimpleNamespace(
            number="3",
            sniff_timestamp="100.000000002",
            sip=SimpleNamespace(call_id="call-a"),
        ),
    ]

    def collect_directional_packets(
        self,
        src_interface,
        dst_interface,
    ):
        return list(packets)

    monkeypatch.setattr(
        MessageCollectorService,
        "get_directional_packets",
        collect_directional_packets,
    )

    service = make_dynamic_evidence_service(
        (pcap, lab, False),
        [
            make_dynamic_evidence("source"),
            make_dynamic_evidence(
                "dependent",
                predicates=[
                    PacketPredicate(
                        field="packet.timestamp",
                        operator=operator,
                        value=EvidenceOperand(
                            evidence_id="source",
                            extract="packet_field",
                            field="packet.timestamp",
                            select=selector,
                        ),
                    )
                ],
            ),
        ],
    )

    assert frame_numbers(service.resolve("dependent")) == expected

    assert frame_numbers(service.resolve("source")) == [5, 2, 3]


# ---------------------------------------------------------
# M2.9 - Dynamic filtering integration regression
# ---------------------------------------------------------


def make_yaml_description(filtering_options):
    data = {
        "test_id": "DYNAMIC_FILTERING_REGRESSION",
        "definitions": {},
        "variations": [
            {
                "name": "VAR_001",
                "ref": "VAR_001.yaml",
                "filtering_options": filtering_options,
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

    return yaml.safe_dump(
        data,
        sort_keys=False,
    )


def load_yaml_description(yaml_text):
    data = yaml.safe_load(yaml_text)

    ConfigService._ConfigService__validate_declarative_schema(
        data=data,
        schema=TEST_DESCRIPTION_SCHEMA,
        context="Dynamic filtering regression",
    )

    description = TDModel.from_dict(data)
    description.validate()

    return description


def build_yaml_evidence_service(
    capture_context,
    yaml_text,
):
    pcap, lab, _ = capture_context

    description = load_yaml_description(yaml_text)

    service = DeclarativeEvidenceService(
        pcap_service=pcap,
        lab_config=lab,
        variation=description.variations[0],
    )

    return description, service


def yaml_evidence(
    evidence_id,
    predicates=None,
    **kwargs,
):
    return {
        "id": evidence_id,
        "message_type": "stimulus",
        "src_interface": SRC_IF,
        "dst_interface": DST_IF,
        "packet_type": "SIP",
        **({"predicates": predicates} if predicates is not None else {}),
        **kwargs,
    }


def yaml_static(
    field,
    value,
    operator="equals",
):
    return {
        "field": field,
        "operator": operator,
        "value": value,
    }


def yaml_dynamic(
    evidence_id,
    field="sip.call_id",
    source_field=None,
    operator="equals",
    **selection,
):
    return {
        "field": field,
        "operator": operator,
        "value": {
            "$evidence": evidence_id,
            "extract": "packet_field",
            "field": source_field or field,
            **selection,
        },
    }


def test_yaml_mixed_dynamic_filtering(capture_context):
    yaml_text = make_yaml_description(
        [
            yaml_evidence(
                "source",
                predicates=[
                    yaml_static(
                        "packet.number",
                        1,
                    ),
                ],
                sip_method="INVITE",
            ),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic("source"),
                    yaml_static(
                        "packet.number",
                        1,
                        operator="greater_than",
                    ),
                ],
            ),
        ]
    )

    description, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    predicate = description.variations[0].filtering_options[1].predicates[0]

    assert isinstance(
        predicate.value,
        EvidenceOperand,
    )

    assert frame_numbers(service.resolve("source")) == [1]

    assert frame_numbers(service.resolve("dependent")) == [3]


def test_yaml_transitive_forward_dependencies(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence(
                "third",
                predicates=[
                    yaml_dynamic("second"),
                ],
            ),
            yaml_evidence(
                "second",
                predicates=[
                    yaml_dynamic("first"),
                    yaml_static(
                        "packet.number",
                        1,
                        operator="greater_than",
                    ),
                ],
            ),
            yaml_evidence(
                "first",
                predicates=[
                    yaml_static(
                        "packet.number",
                        1,
                    ),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    results = service.resolve_all()

    assert list(results) == [
        "third",
        "second",
        "first",
    ]

    assert frame_numbers(results["first"]) == [1]
    assert frame_numbers(results["second"]) == [3]
    assert frame_numbers(results["third"]) == [1, 3]


@pytest.mark.parametrize(
    ("selection", "expected"),
    [
        ({}, [1]),
        ({"select": "first"}, [1]),
        ({"select": "last"}, [4]),
        ({"select": "index", "index": 1}, [3]),
        ({"select": "index", "index": 99}, []),
    ],
)
def test_yaml_explicit_packet_selection(
    capture_context,
    selection,
    expected,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence("source"),
            yaml_evidence(
                "selected",
                predicates=[
                    yaml_dynamic(
                        "source",
                        field="packet.number",
                        **selection,
                    ),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    assert frame_numbers(service.resolve("selected")) == expected

    assert frame_numbers(service.resolve("source")) == [1, 3, 4]


def test_yaml_transitive_missing_evidence(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence(
                "missing",
                predicates=[
                    yaml_static(
                        "packet.number",
                        999,
                    ),
                ],
            ),
            yaml_evidence(
                "intermediate",
                predicates=[
                    yaml_dynamic(
                        "missing",
                        operator="not_equals",
                    ),
                ],
            ),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic("intermediate"),
                ],
            ),
            yaml_evidence(
                "independent",
                predicates=[
                    yaml_static(
                        "packet.number",
                        1,
                    ),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    assert service.resolve("dependent") == []
    assert service.resolve("intermediate") == []
    assert service.resolve("missing") == []

    assert frame_numbers(service.resolve("independent")) == [1]


def test_yaml_partial_operand_resolution(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence(
                "valid_source",
                predicates=[
                    yaml_static(
                        "packet.number",
                        1,
                    ),
                ],
            ),
            yaml_evidence(
                "empty_source",
                predicates=[
                    yaml_static(
                        "packet.number",
                        999,
                    ),
                ],
            ),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic("valid_source"),
                    yaml_dynamic(
                        "empty_source",
                        field="packet.number",
                        operator="not_equals",
                    ),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    assert frame_numbers(service.resolve("valid_source")) == [1]

    assert service.resolve("dependent") == []


def test_yaml_dynamic_configuration_round_trip(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence("source"),
            yaml_evidence(
                "selected",
                predicates=[
                    yaml_dynamic(
                        "source",
                        field="packet.number",
                        select="index",
                        index=1,
                    ),
                ],
            ),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic("selected"),
                ],
            ),
        ]
    )

    original, original_service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    serialized = original.to_dict()

    # Preserve the original schema-required definitions
    # section, which is not retained by the TD model.
    serialized["definitions"] = {}

    restored_yaml = yaml.safe_dump(
        serialized,
        sort_keys=False,
    )

    restored, restored_service = build_yaml_evidence_service(
        capture_context,
        restored_yaml,
    )

    assert original.to_dict() == restored.to_dict()

    original_results = original_service.resolve_all()
    restored_results = restored_service.resolve_all()

    assert list(original_results) == list(restored_results)

    for evidence_id in original_results:
        assert frame_numbers(original_results[evidence_id]) == frame_numbers(
            restored_results[evidence_id]
        )

    assert frame_numbers(restored_results["selected"]) == [3]


def test_yaml_resolution_preserves_configuration(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence("source"),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic(
                        "source",
                        select="last",
                    ),
                ],
            ),
        ]
    )

    description, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    original = description.to_dict()

    service.resolve_all()
    service.clear_cache()
    service.resolve_all()

    assert description.to_dict() == original


def test_yaml_dependency_graph_cache_invalidation(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence(
                "source",
                predicates=[
                    yaml_static(
                        "packet.number",
                        1,
                    ),
                ],
            ),
            yaml_evidence(
                "left",
                predicates=[
                    yaml_dynamic("source"),
                ],
            ),
            yaml_evidence(
                "right",
                predicates=[
                    yaml_dynamic("source"),
                ],
            ),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic("left"),
                    yaml_dynamic("right"),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    first = service.resolve_all()
    cached = service.resolve_all()

    for evidence_id in first:
        assert first[evidence_id] is cached[evidence_id]

    service.clear_cache()

    refreshed = service.resolve_all()

    for evidence_id in first:
        assert first[evidence_id] is not refreshed[evidence_id]

        assert frame_numbers(first[evidence_id]) == frame_numbers(
            refreshed[evidence_id]
        )

    assert frame_numbers(refreshed["dependent"]) == [1, 3]


def test_yaml_empty_dependency_cache_invalidation(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence(
                "source",
                predicates=[
                    yaml_static(
                        "packet.number",
                        999,
                    ),
                ],
            ),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic("source"),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    first = service.resolve_all()
    cached = service.resolve_all()

    assert first["source"] == []
    assert first["dependent"] == []

    assert first["source"] is cached["source"]
    assert first["dependent"] is cached["dependent"]

    service.clear_cache()

    refreshed = service.resolve_all()

    assert refreshed["source"] == []
    assert refreshed["dependent"] == []

    assert refreshed["source"] is not first["source"]
    assert refreshed["dependent"] is not first["dependent"]


@pytest.mark.parametrize(
    ("selector", "operator", "expected"),
    [
        ("earliest", "equals", [2]),
        ("latest", "equals", [5]),
        ("earliest", "greater_than", [5, 3]),
        ("latest", "less_than", [2, 3]),
    ],
)
def test_yaml_chronological_dynamic_filtering(
    capture_context,
    monkeypatch,
    selector,
    operator,
    expected,
):
    packets = [
        SimpleNamespace(
            number="5",
            sniff_timestamp="100.000000003",
            sip=SimpleNamespace(call_id="call-a"),
        ),
        SimpleNamespace(
            number="2",
            sniff_timestamp="100.000000001",
            sip=SimpleNamespace(call_id="call-a"),
        ),
        SimpleNamespace(
            number="3",
            sniff_timestamp="100.000000002",
            sip=SimpleNamespace(call_id="call-a"),
        ),
    ]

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

    yaml_text = make_yaml_description(
        [
            yaml_evidence("source"),
            yaml_evidence(
                "dependent",
                predicates=[
                    yaml_dynamic(
                        "source",
                        field="packet.timestamp",
                        operator=operator,
                        select=selector,
                    ),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    assert frame_numbers(service.resolve("dependent")) == expected

    assert frame_numbers(service.resolve("source")) == [5, 2, 3]


def test_yaml_legacy_filtering_without_predicates(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence("legacy"),
        ]
    )

    description, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    evidence = description.variations[0].filtering_options[0]

    assert evidence.predicates == []

    assert frame_numbers(service.resolve("legacy")) == [1, 3, 4]


def test_yaml_static_and_dynamic_coexistence(
    capture_context,
):
    yaml_text = make_yaml_description(
        [
            yaml_evidence("legacy"),
            yaml_evidence(
                "static",
                predicates=[
                    yaml_static(
                        "packet.number",
                        1,
                    ),
                ],
            ),
            yaml_evidence(
                "dynamic",
                predicates=[
                    yaml_dynamic("static"),
                ],
            ),
        ]
    )

    _, service = build_yaml_evidence_service(
        capture_context,
        yaml_text,
    )

    results = service.resolve_all()

    assert frame_numbers(results["legacy"]) == [1, 3, 4]
    assert frame_numbers(results["static"]) == [1]
    assert frame_numbers(results["dynamic"]) == [1, 3]


@pytest.mark.parametrize(
    ("filtering_options", "expected_error"),
    [
        (
            [
                yaml_evidence(
                    "source",
                    predicates=[
                        yaml_dynamic("unknown"),
                    ],
                ),
            ],
            "Unknown evidence dependency",
        ),
        (
            [
                yaml_evidence(
                    "source",
                    predicates=[
                        yaml_dynamic("source"),
                    ],
                ),
            ],
            "Circular evidence dependency",
        ),
        (
            [
                yaml_evidence(
                    "first",
                    predicates=[
                        yaml_dynamic("second"),
                    ],
                ),
                yaml_evidence(
                    "second",
                    predicates=[
                        yaml_dynamic("first"),
                    ],
                ),
            ],
            "Circular evidence dependency",
        ),
        (
            [
                yaml_evidence("source"),
                yaml_evidence(
                    "dependent",
                    predicates=[
                        yaml_dynamic(
                            "source",
                            field="sip.call_id",
                            source_field="packet.number",
                        ),
                    ],
                ),
            ],
            "Incompatible dynamic operand types",
        ),
        (
            [
                yaml_evidence("source"),
                yaml_evidence(
                    "dependent",
                    predicates=[
                        yaml_dynamic(
                            "source",
                            select="index",
                            index=-1,
                        ),
                    ],
                ),
            ],
            "non-negative integer index",
        ),
    ],
)
def test_yaml_invalid_dynamic_configuration(
    filtering_options,
    expected_error,
):
    yaml_text = make_yaml_description(filtering_options)

    with pytest.raises(
        ValueError,
        match=expected_error,
    ):
        load_yaml_description(yaml_text)
