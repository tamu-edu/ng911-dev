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
)

SRC_IF = "IF_OSP_BCF"
DST_IF = "IF_BCF_OSP"


def make_http_packet(
    number,
    stream=None,
    method=None,
    uri=None,
    full_uri=None,
    status_code=None,
    request_in=None,
    response_in=None,
    timestamp=None,
    layer_name="http",
):
    http = {}

    if method is not None:
        http["request_method"] = method

    if uri is not None:
        http["request_uri"] = uri

    if full_uri is not None:
        http["request_full_uri"] = full_uri

    if status_code is not None:
        http["response_code"] = str(status_code)

    if request_in is not None:
        http["request_in"] = str(request_in)

    if response_in is not None:
        http["response_in"] = str(response_in)

    attributes = {
        "number": str(number),
        "sniff_timestamp": str(timestamp if timestamp is not None else number),
        layer_name: SimpleNamespace(**http),
    }

    if stream is not None:
        attributes["tcp"] = SimpleNamespace(
            stream=str(stream),
        )

    return SimpleNamespace(**attributes)


def static(field, value, operator="equals"):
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
):
    return PacketPredicate(
        field=field,
        operator=operator,
        value=EvidenceOperand(
            evidence_id=evidence_id,
            extract="packet_field",
            field=source_field or field,
            select=select,
        ),
    )


def make_evidence(
    evidence_id,
    predicates=None,
    reverse=False,
    **kwargs,
):
    return EvidenceFilter(
        **{
            "id": evidence_id,
            "message_type": "stimulus",
            "src_interface": (DST_IF if reverse else SRC_IF),
            "dst_interface": (SRC_IF if reverse else DST_IF),
            "packet_type": "HTTP",
            "predicates": predicates or [],
            **kwargs,
        }
    )


def frame_numbers(packets):
    return [int(packet.number) for packet in packets]


@pytest.fixture
def build_service(monkeypatch):
    def build(
        evidence_definitions,
        forward_packets,
        reverse_packets=None,
    ):
        interfaces = {
            SRC_IF: {"ip": "10.0.0.1"},
            DST_IF: {"ip": "10.0.0.2"},
        }

        routes = {
            (SRC_IF, DST_IF): forward_packets,
            (DST_IF, SRC_IF): reverse_packets or [],
        }

        def collect(
            self,
            src_interface,
            dst_interface,
        ):
            return list(
                routes.get(
                    (src_interface, dst_interface),
                    [],
                )
            )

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
            name="VAR_HTTP_CORRELATION",
            ref="VAR_HTTP_CORRELATION.yaml",
            filtering_options=evidence_definitions,
        )

        return DeclarativeEvidenceService(
            pcap_service=pcap,
            lab_config=lab,
            variation=variation,
        )

    return build


def test_http_response_by_request_frame(build_service):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
    )

    unrelated_response = make_http_packet(
        3,
        stream=7,
        status_code=200,
        request_in=2,
    )

    expected_response = make_http_packet(
        4,
        stream=7,
        status_code=200,
        request_in=1,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "request",
                predicates=[
                    static("http.request_uri", "/lost"),
                ],
            ),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                    static("http.response_code", 200),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=[
            unrelated_response,
            expected_response,
        ],
    )

    assert frame_numbers(service.resolve("response")) == [4]


def test_http_response_by_response_frame(build_service):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
        response_in=4,
    )

    responses = [
        make_http_packet(
            3,
            stream=7,
            status_code=200,
        ),
        make_http_packet(
            4,
            stream=7,
            status_code=200,
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "packet.number",
                        source_field="http.response_in",
                    ),
                    static("http.response_code", 200),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("response")) == [4]


def test_http_bidirectional_frame_correlation(
    build_service,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
        response_in=4,
    )

    responses = [
        make_http_packet(
            3,
            stream=7,
            status_code=200,
            request_in=1,
        ),
        make_http_packet(
            4,
            stream=7,
            status_code=200,
            request_in=1,
        ),
        make_http_packet(
            5,
            stream=7,
            status_code=200,
            request_in=2,
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "packet.number",
                        source_field="http.response_in",
                    ),
                    dynamic(
                        "request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("response")) == [4]


def test_http_request_from_response(build_service):
    requests = [
        make_http_packet(
            1,
            stream=7,
            method="POST",
            uri="/lost",
        ),
        make_http_packet(
            2,
            stream=7,
            method="GET",
            uri="/health",
        ),
    ]

    response = make_http_packet(
        3,
        stream=7,
        status_code=200,
        request_in=2,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "response",
                reverse=True,
            ),
            make_evidence(
                "original_request",
                predicates=[
                    dynamic(
                        "response",
                        "packet.number",
                        source_field="http.request_in",
                    ),
                ],
            ),
        ],
        forward_packets=requests,
        reverse_packets=[response],
    )

    assert frame_numbers(service.resolve("original_request")) == [2]


def test_http_persistent_connection_transactions(
    build_service,
):
    requests = [
        make_http_packet(
            1,
            stream=7,
            method="POST",
            uri="/lost",
            response_in=2,
        ),
        make_http_packet(
            3,
            stream=7,
            method="GET",
            uri="/health",
            response_in=4,
        ),
    ]

    responses = [
        make_http_packet(
            2,
            stream=7,
            status_code=200,
            request_in=1,
        ),
        make_http_packet(
            4,
            stream=7,
            status_code=200,
            request_in=3,
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "lost_request",
                predicates=[
                    static("http.request_uri", "/lost"),
                ],
            ),
            make_evidence(
                "health_request",
                predicates=[
                    static("http.request_uri", "/health"),
                ],
            ),
            make_evidence(
                "lost_response",
                reverse=True,
                predicates=[
                    dynamic(
                        "lost_request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                ],
            ),
            make_evidence(
                "health_response",
                reverse=True,
                predicates=[
                    dynamic(
                        "health_request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                ],
            ),
        ],
        forward_packets=requests,
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("lost_response")) == [2]

    assert frame_numbers(service.resolve("health_response")) == [4]


def test_http_tcp_stream_correlation(build_service):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
    )

    responses = [
        make_http_packet(
            2,
            stream=8,
            status_code=200,
        ),
        make_http_packet(
            3,
            stream=7,
            status_code=200,
        ),
        make_http_packet(
            4,
            stream=9,
            status_code=200,
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "same_connection",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "tcp.stream",
                    ),
                    static("http.response_code", 200),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("same_connection")) == [3]


def test_http_stream_does_not_identify_transaction(
    build_service,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
    )

    responses = [
        make_http_packet(
            2,
            stream=7,
            status_code=200,
        ),
        make_http_packet(
            3,
            stream=7,
            status_code=404,
        ),
        make_http_packet(
            4,
            stream=7,
            status_code=200,
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "connection_responses",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "tcp.stream",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("connection_responses")) == [2, 3, 4]


def test_http_temporal_correlation(build_service):
    request = make_http_packet(
        3,
        stream=7,
        method="POST",
        uri="/lost",
        timestamp="100.000000002",
    )

    responses = [
        make_http_packet(
            1,
            stream=7,
            status_code=200,
            timestamp="100.000000001",
        ),
        make_http_packet(
            4,
            stream=8,
            status_code=200,
            timestamp="100.000000003",
        ),
        make_http_packet(
            5,
            stream=7,
            status_code=200,
            timestamp="100.000000004",
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "tcp.stream",
                    ),
                    dynamic(
                        "request",
                        "packet.timestamp",
                        operator="greater_than",
                    ),
                    static("http.response_code", 200),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("response")) == [5]


def test_http_earliest_candidate_response(
    build_service,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
        timestamp="100.0",
    )

    responses = [
        make_http_packet(
            5,
            stream=7,
            status_code=200,
            timestamp="105.0",
        ),
        make_http_packet(
            3,
            stream=7,
            status_code=200,
            timestamp="103.0",
        ),
        make_http_packet(
            4,
            stream=7,
            status_code=200,
            timestamp="104.0",
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "candidate_responses",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "tcp.stream",
                    ),
                    dynamic(
                        "request",
                        "packet.timestamp",
                        operator="greater_than",
                    ),
                ],
            ),
            make_evidence(
                "earliest_response",
                reverse=True,
                predicates=[
                    dynamic(
                        "candidate_responses",
                        "packet.number",
                        select="earliest",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("candidate_responses")) == [5, 3, 4]

    assert frame_numbers(service.resolve("earliest_response")) == [3]


def test_http_missing_response_in_does_not_fallback(
    build_service,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
    )

    response = make_http_packet(
        2,
        stream=7,
        status_code=200,
        request_in=1,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "packet.number",
                        source_field="http.response_in",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=[response],
    )

    assert service.resolve("response") == []


def test_http_missing_request_in_does_not_match(
    build_service,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
    )

    response = make_http_packet(
        2,
        stream=7,
        status_code=200,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=[response],
    )

    assert service.resolve("response") == []


def test_http_missing_tcp_stream(build_service):
    request = make_http_packet(
        1,
        method="POST",
        uri="/lost",
    )

    response = make_http_packet(
        2,
        stream=7,
        status_code=200,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "tcp.stream",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=[response],
    )

    assert service.resolve("response") == []


def test_http_unavailable_referenced_frame(
    build_service,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
        response_in=999,
    )

    response = make_http_packet(
        2,
        stream=7,
        status_code=200,
        request_in=1,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence("request"),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "packet.number",
                        source_field="http.response_in",
                    ),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=[response],
    )

    assert service.resolve("response") == []


@pytest.mark.parametrize(
    "layer_name",
    ["http", "HTTP/JSON"],
)
def test_http_layer_correlation(
    build_service,
    layer_name,
):
    request = make_http_packet(
        1,
        stream=7,
        method="POST",
        uri="/lost",
        response_in=2,
        layer_name=layer_name,
    )

    response = make_http_packet(
        2,
        stream=7,
        status_code=200,
        request_in=1,
        layer_name=layer_name,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "request",
                predicates=[
                    static("http.request_uri", "/lost"),
                ],
            ),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "packet.number",
                        source_field="http.response_in",
                    ),
                    dynamic(
                        "request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                    static("http.response_code", 200),
                ],
            ),
        ],
        forward_packets=[request],
        reverse_packets=[response],
    )

    assert frame_numbers(service.resolve("response")) == [2]


def test_http_full_request_uri_filtering(
    build_service,
):
    requests = [
        make_http_packet(
            1,
            stream=7,
            method="POST",
            uri="/lost",
            full_uri="https://ecrf-a.example.org/lost",
            response_in=3,
        ),
        make_http_packet(
            2,
            stream=8,
            method="POST",
            uri="/lost",
            full_uri="https://ecrf-b.example.org/lost",
            response_in=4,
        ),
    ]

    responses = [
        make_http_packet(
            3,
            stream=7,
            status_code=200,
            request_in=1,
        ),
        make_http_packet(
            4,
            stream=8,
            status_code=200,
            request_in=2,
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "request",
                predicates=[
                    static(
                        "http.request_full_uri",
                        "https://ecrf-b.example.org/lost",
                    ),
                ],
            ),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic(
                        "request",
                        "http.request_in",
                        source_field="packet.number",
                    ),
                ],
            ),
        ],
        forward_packets=requests,
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("request")) == [2]

    assert frame_numbers(service.resolve("response")) == [4]
