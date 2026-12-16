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


def make_sip_packet(
    number,
    call_id,
    cseq,
    cseq_method,
    branch,
    from_tag="caller-a",
    to_tag=None,
    method=None,
    status_code=None,
    timestamp=None,
    event=None,
):
    sip = {
        "call_id": call_id,
        "cseq": f"{cseq} {cseq_method}",
        "cseq_method": cseq_method,
        "via_branch": branch,
        "from_tag": from_tag,
    }

    if to_tag is not None:
        sip["to_tag"] = to_tag

    if method is not None:
        sip["method"] = method

    if status_code is not None:
        sip["status_code"] = str(status_code)

    if event is not None:
        sip["event"] = event

    return SimpleNamespace(
        number=str(number),
        sniff_timestamp=str(timestamp if timestamp is not None else number),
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
            "packet_type": "SIP",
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
        reverse_packets = reverse_packets or []

        interfaces = {
            SRC_IF: {"ip": "10.0.0.1"},
            DST_IF: {"ip": "10.0.0.2"},
        }

        routes = {
            (SRC_IF, DST_IF): forward_packets,
            (DST_IF, SRC_IF): reverse_packets,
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
            name="VAR_SIP_CORRELATION",
            ref="VAR_SIP_CORRELATION.yaml",
            filtering_options=evidence_definitions,
        )

        return DeclarativeEvidenceService(
            pcap_service=pcap,
            lab_config=lab,
            variation=variation,
        )

    return build


def test_sip_multiple_call_correlation(build_service):
    invite_a = make_sip_packet(
        1,
        "call-a",
        1,
        "INVITE",
        "branch-a",
        method="INVITE",
    )

    invite_b = make_sip_packet(
        2,
        "call-b",
        1,
        "INVITE",
        "branch-b",
        method="INVITE",
    )

    response_b = make_sip_packet(
        3,
        "call-b",
        1,
        "INVITE",
        "branch-b",
        status_code=200,
    )

    response_a = make_sip_packet(
        4,
        "call-a",
        1,
        "INVITE",
        "branch-a",
        status_code=200,
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "invite",
                predicates=[
                    static("packet.number", 1),
                ],
            ),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic("invite", "sip.call_id"),
                    static("sip.status_code", 200),
                ],
            ),
        ],
        forward_packets=[invite_a, invite_b],
        reverse_packets=[response_b, response_a],
    )

    assert frame_numbers(service.resolve("response")) == [4]


def test_sip_reinvite_transaction_correlation(
    build_service,
):
    invite = make_sip_packet(
        1,
        "call-a",
        10,
        "INVITE",
        "branch-a",
        method="INVITE",
    )

    reinvite = make_sip_packet(
        3,
        "call-a",
        11,
        "INVITE",
        "branch-b",
        method="INVITE",
        to_tag="callee-a",
    )

    original_response = make_sip_packet(
        2,
        "call-a",
        10,
        "INVITE",
        "branch-a",
        status_code=200,
        to_tag="callee-a",
    )

    reinvite_response = make_sip_packet(
        4,
        "call-a",
        11,
        "INVITE",
        "branch-b",
        status_code=200,
        to_tag="callee-a",
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "reinvite",
                predicates=[
                    static("packet.number", 3),
                ],
            ),
            make_evidence(
                "reinvite_response",
                reverse=True,
                predicates=[
                    dynamic("reinvite", "sip.call_id"),
                    dynamic("reinvite", "sip.via_branch"),
                    dynamic("reinvite", "sip.cseq"),
                    dynamic("reinvite", "sip.cseq_method"),
                    static("sip.status_code", 200),
                ],
            ),
        ],
        forward_packets=[invite, reinvite],
        reverse_packets=[
            original_response,
            reinvite_response,
        ],
    )

    assert frame_numbers(service.resolve("reinvite_response")) == [4]


def test_sip_transaction_multiple_responses(
    build_service,
):
    invite = make_sip_packet(
        1,
        "call-a",
        1,
        "INVITE",
        "branch-a",
        method="INVITE",
    )

    responses = [
        make_sip_packet(
            2,
            "call-a",
            1,
            "INVITE",
            "branch-a",
            status_code=100,
        ),
        make_sip_packet(
            3,
            "call-a",
            1,
            "INVITE",
            "branch-a",
            status_code=180,
            to_tag="callee-a",
        ),
        make_sip_packet(
            4,
            "call-a",
            1,
            "INVITE",
            "branch-a",
            status_code=183,
            to_tag="callee-a",
        ),
        make_sip_packet(
            5,
            "call-a",
            1,
            "INVITE",
            "branch-a",
            status_code=200,
            to_tag="callee-a",
        ),
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence("invite"),
            make_evidence(
                "transaction_responses",
                reverse=True,
                predicates=[
                    dynamic("invite", "sip.call_id"),
                    dynamic("invite", "sip.via_branch"),
                    dynamic("invite", "sip.cseq_method"),
                ],
            ),
            make_evidence(
                "final_response",
                reverse=True,
                predicates=[
                    dynamic("invite", "sip.call_id"),
                    dynamic("invite", "sip.via_branch"),
                    static(
                        "sip.status_code",
                        200,
                        operator="greater_or_equal",
                    ),
                ],
            ),
        ],
        forward_packets=[invite],
        reverse_packets=responses,
    )

    assert frame_numbers(service.resolve("transaction_responses")) == [2, 3, 4, 5]

    assert frame_numbers(service.resolve("final_response")) == [5]


def test_sip_forked_dialog_correlation(build_service):
    response_a = make_sip_packet(
        2,
        "call-a",
        1,
        "INVITE",
        "branch-a",
        status_code=200,
        to_tag="callee-a",
    )

    response_b = make_sip_packet(
        3,
        "call-a",
        1,
        "INVITE",
        "branch-a",
        status_code=200,
        to_tag="callee-b",
    )

    bye_a = make_sip_packet(
        4,
        "call-a",
        2,
        "BYE",
        "branch-bye-a",
        method="BYE",
        to_tag="callee-a",
    )

    bye_b = make_sip_packet(
        5,
        "call-a",
        3,
        "BYE",
        "branch-bye-b",
        method="BYE",
        to_tag="callee-b",
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "selected_dialog",
                reverse=True,
                predicates=[
                    static("packet.number", 2),
                ],
            ),
            make_evidence(
                "dialog_bye",
                predicates=[
                    static("sip.method", "BYE"),
                    dynamic(
                        "selected_dialog",
                        "sip.call_id",
                    ),
                    dynamic(
                        "selected_dialog",
                        "sip.from_tag",
                    ),
                    dynamic(
                        "selected_dialog",
                        "sip.to_tag",
                    ),
                ],
            ),
        ],
        forward_packets=[bye_a, bye_b],
        reverse_packets=[response_a, response_b],
    )

    assert frame_numbers(service.resolve("dialog_bye")) == [4]


def test_sip_reverse_dialog_tag_mapping(build_service):
    established_dialog = make_sip_packet(
        2,
        "call-a",
        1,
        "INVITE",
        "branch-a",
        status_code=200,
        from_tag="caller-a",
        to_tag="callee-a",
    )

    reverse_bye = make_sip_packet(
        3,
        "call-a",
        10,
        "BYE",
        "branch-bye",
        method="BYE",
        from_tag="callee-a",
        to_tag="caller-a",
    )

    unrelated_bye = make_sip_packet(
        4,
        "call-a",
        11,
        "BYE",
        "branch-other",
        method="BYE",
        from_tag="callee-b",
        to_tag="caller-a",
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "dialog",
                reverse=True,
                predicates=[
                    static("sip.status_code", 200),
                ],
            ),
            make_evidence(
                "reverse_bye",
                reverse=True,
                predicates=[
                    static("sip.method", "BYE"),
                    dynamic("dialog", "sip.call_id"),
                    dynamic(
                        "dialog",
                        "sip.from_tag",
                        source_field="sip.to_tag",
                    ),
                    dynamic(
                        "dialog",
                        "sip.to_tag",
                        source_field="sip.from_tag",
                    ),
                ],
            ),
        ],
        forward_packets=[],
        reverse_packets=[
            established_dialog,
            reverse_bye,
            unrelated_bye,
        ],
    )

    assert frame_numbers(service.resolve("reverse_bye")) == [3]


def test_sip_cancel_transaction_correlation(build_service):
    invite = make_sip_packet(
        1,
        "call-a",
        10,
        "INVITE",
        "branch-a",
        method="INVITE",
    )

    cancel = make_sip_packet(
        2,
        "call-a",
        10,
        "CANCEL",
        "branch-a",
        method="CANCEL",
    )

    cancel_response = make_sip_packet(
        3,
        "call-a",
        10,
        "CANCEL",
        "branch-a",
        status_code=200,
        to_tag="callee-a",
    )

    invite_response = make_sip_packet(
        4,
        "call-a",
        10,
        "INVITE",
        "branch-a",
        status_code=487,
        to_tag="callee-a",
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "invite",
                predicates=[
                    static("sip.method", "INVITE"),
                ],
            ),
            make_evidence(
                "cancel",
                predicates=[
                    static("sip.method", "CANCEL"),
                    dynamic("invite", "sip.call_id"),
                    dynamic("invite", "sip.via_branch"),
                    dynamic("invite", "sip.cseq"),
                ],
            ),
            make_evidence(
                "cancel_response",
                reverse=True,
                predicates=[
                    dynamic("cancel", "sip.call_id"),
                    dynamic("cancel", "sip.via_branch"),
                    dynamic("cancel", "sip.cseq"),
                    dynamic("cancel", "sip.cseq_method"),
                ],
            ),
            make_evidence(
                "invite_response",
                reverse=True,
                predicates=[
                    dynamic("invite", "sip.call_id"),
                    dynamic("invite", "sip.via_branch"),
                    dynamic("invite", "sip.cseq_method"),
                ],
            ),
        ],
        forward_packets=[invite, cancel],
        reverse_packets=[
            cancel_response,
            invite_response,
        ],
    )

    assert frame_numbers(service.resolve("cancel")) == [2]

    assert frame_numbers(service.resolve("cancel_response")) == [3]

    assert frame_numbers(service.resolve("invite_response")) == [4]


@pytest.mark.parametrize(
    ("response_code", "ack_branch"),
    [
        (200, "branch-new"),
        (486, "branch-invite"),
    ],
)
def test_sip_ack_correlation(
    build_service,
    response_code,
    ack_branch,
):
    invite = make_sip_packet(
        1,
        "call-a",
        10,
        "INVITE",
        "branch-invite",
        method="INVITE",
    )

    response = make_sip_packet(
        2,
        "call-a",
        10,
        "INVITE",
        "branch-invite",
        status_code=response_code,
        to_tag="callee-a",
    )

    ack = make_sip_packet(
        3,
        "call-a",
        10,
        "ACK",
        ack_branch,
        method="ACK",
        to_tag="callee-a",
    )

    unrelated_ack = make_sip_packet(
        4,
        "call-a",
        11,
        "ACK",
        "branch-other",
        method="ACK",
        to_tag="callee-a",
    )

    ack_predicates = [
        static("sip.method", "ACK"),
        dynamic("response", "sip.call_id"),
        dynamic("response", "sip.cseq"),
        dynamic("response", "sip.from_tag"),
        dynamic("response", "sip.to_tag"),
        dynamic(
            "response",
            "packet.timestamp",
            operator="greater_than",
        ),
    ]

    if response_code >= 300:
        ack_predicates.append(
            dynamic(
                "invite",
                "sip.via_branch",
            )
        )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "invite",
                predicates=[
                    static("sip.method", "INVITE"),
                ],
            ),
            make_evidence(
                "response",
                reverse=True,
                predicates=[
                    dynamic("invite", "sip.call_id"),
                    dynamic("invite", "sip.via_branch"),
                    static(
                        "sip.status_code",
                        response_code,
                    ),
                ],
            ),
            make_evidence(
                "ack",
                predicates=ack_predicates,
            ),
        ],
        forward_packets=[
            invite,
            ack,
            unrelated_ack,
        ],
        reverse_packets=[response],
    )

    assert frame_numbers(service.resolve("ack")) == [3]


def test_sip_retransmissions_are_preserved(build_service):
    invites = [
        make_sip_packet(
            number,
            "call-a",
            10,
            "INVITE",
            "branch-a",
            method="INVITE",
        )
        for number in [1, 3, 5]
    ]

    unrelated_invite = make_sip_packet(
        6,
        "call-b",
        10,
        "INVITE",
        "branch-b",
        method="INVITE",
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "original_invite",
                predicates=[
                    static("packet.number", 1),
                ],
            ),
            make_evidence(
                "related_invites",
                predicates=[
                    static("sip.method", "INVITE"),
                    dynamic(
                        "original_invite",
                        "sip.call_id",
                    ),
                    dynamic(
                        "original_invite",
                        "sip.via_branch",
                    ),
                    dynamic(
                        "original_invite",
                        "sip.cseq",
                    ),
                ],
            ),
        ],
        forward_packets=[
            *invites,
            unrelated_invite,
        ],
    )

    assert frame_numbers(service.resolve("related_invites")) == [1, 3, 5]


def test_sip_retransmission_temporal_filtering(
    build_service,
):
    invites = [
        make_sip_packet(
            number,
            "call-a",
            10,
            "INVITE",
            "branch-a",
            method="INVITE",
        )
        for number in [1, 3, 5]
    ]

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "invites",
                predicates=[
                    static("sip.method", "INVITE"),
                ],
            ),
            make_evidence(
                "later_invites",
                predicates=[
                    dynamic(
                        "invites",
                        "sip.call_id",
                        select="earliest",
                    ),
                    dynamic(
                        "invites",
                        "sip.via_branch",
                        select="earliest",
                    ),
                    dynamic(
                        "invites",
                        "sip.cseq",
                        select="earliest",
                    ),
                    dynamic(
                        "invites",
                        "packet.timestamp",
                        operator="greater_than",
                        select="earliest",
                    ),
                ],
            ),
        ],
        forward_packets=invites,
    )

    assert frame_numbers(service.resolve("later_invites")) == [3, 5]


def test_sip_subscription_event_correlation(build_service):
    subscribe = make_sip_packet(
        1,
        "subscription-a",
        1,
        "SUBSCRIBE",
        "branch-a",
        method="SUBSCRIBE",
        event="presence",
    )

    notify = make_sip_packet(
        2,
        "subscription-a",
        1,
        "NOTIFY",
        "branch-b",
        method="NOTIFY",
        event="presence",
    )

    unrelated_notify = make_sip_packet(
        3,
        "subscription-a",
        2,
        "NOTIFY",
        "branch-c",
        method="NOTIFY",
        event="dialog",
    )

    service = build_service(
        evidence_definitions=[
            make_evidence(
                "subscribe",
                predicates=[
                    static("sip.method", "SUBSCRIBE"),
                ],
            ),
            make_evidence(
                "notify",
                reverse=True,
                predicates=[
                    static("sip.method", "NOTIFY"),
                    dynamic("subscribe", "sip.call_id"),
                    dynamic("subscribe", "sip.event"),
                ],
            ),
        ],
        forward_packets=[subscribe],
        reverse_packets=[
            notify,
            unrelated_notify,
        ],
    )

    assert frame_numbers(service.resolve("notify")) == [2]
