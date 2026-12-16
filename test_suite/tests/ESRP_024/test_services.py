from dataclasses import dataclass, field
from typing import Optional

from pyshark.packet.packet import Packet

from checks.general.checks import is_data_present, is_test_data_the_same
from enums import SIPMethodEnum, SIPStatusCodeEnum
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import MessageFilter, RunVariation
from services.messages.packet_fetcher import PacketFetcher
from services.messages.sip.inner_types.call_id import CallId
from services.messages.sip.inner_types.sip_address import SipAddress
from services.messages.sip.sip_message import SipMessage
from services.pcap_service import PcapCaptureService
from services.test_services.errors.var_not_found_error import VariationNotFoundError
from services.test_services.test_assessment_service import TestCheck
from tests.ESRP_024.checks import (
    check_ack_cseq_method,
    check_ack_max_forwards,
    check_ack_new_branch,
    check_ack_sent,
    check_exchanges_the_same,
)
from tests.ESRP_024.constants import (
    EXPECTED_ANSWER_CODE,
    NOT_RUN_NO_ACK,
    NOT_RUN_NO_ANSWER_FROM_CHFE,
    NOT_RUN_NO_BCF_SDP_ANSWER,
    NOT_RUN_NO_BYE_OK,
    NOT_RUN_NO_CANCEL_OK,
    NOT_RUN_NO_SIP_BYE,
    NOT_RUN_NO_SIP_CANCEL,
    NOT_RUN_NO_STIMULUS,
    VARIATION_LATE_OFFER,
    VARIATION_WITH_BYE,
    VARIATIONS,
    VARIATIONS_ACK_FOR_2XX,
    VARIATIONS_ACK_FOR_NON_2XX,
    VARIATIONS_WITH_CANCEL,
)


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
) -> tuple[str, str, str, str]:
    """
    Retrieve required filtering params to work with the pcap file
    :param lab_config: LabConfig instance
    :param filtering_options: list of MessageFilter
    :return: Tuple (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip)
    """
    messages_by_type = {m.message_type: m for m in filtering_options or []}
    stimulus = messages_by_type.get(FilterMessageType.STIMULUS)
    output = messages_by_type.get(FilterMessageType.OUTPUT)

    if not (stimulus and output):
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "parameters for filtering"
        )

    ip_by_interface = {
        interface.name: interface.ip
        for entity in lab_config.entities
        for interface in entity.interfaces
    }

    stimulus_src_ip = ip_by_interface.get(stimulus.src_interface)
    stimulus_dst_ip = ip_by_interface.get(stimulus.dst_interface)
    out_src_ip = ip_by_interface.get(output.src_interface)
    out_dst_ip = ip_by_interface.get(output.dst_interface)

    if None in (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip):
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    return stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip


def _get_variation_number(variation: RunVariation) -> int:
    variation_number = VARIATIONS.get(variation.name)
    if variation_number is None:
        raise VariationNotFoundError(
            f"Unknown variation name: '{variation.name}'\n"
            f"Expected variation names by Test Case: '{VARIATIONS}'"
        )
    return variation_number


@dataclass
class AckExchange:
    """
    One ESRP -> CHFE INVITE (initial or re-INVITE), the CHFE final response to it
    and the ESRP ACK for that response (None if the ESRP did not send one).
    """

    label: str
    ack_message: Optional[Packet] = None

    # ESRP -> CHFE INVITE
    invite_request_uri: Optional[str] = None
    invite_branch: Optional[str] = None
    invite_from: Optional[SipAddress] = None
    invite_call_id: Optional[CallId] = None
    invite_cseq_number: Optional[int] = None
    invite_route: Optional[list[SipAddress]] = None

    # CHFE -> ESRP final response to the INVITE
    answer_to: Optional[SipAddress] = None
    answer_contact_uri: Optional[str] = None

    # ESRP -> CHFE ACK for the final response
    ack_request_uri: Optional[str] = None
    ack_branch: Optional[str] = None
    ack_from: Optional[SipAddress] = None
    ack_to: Optional[SipAddress] = None
    ack_call_id: Optional[CallId] = None
    ack_cseq_number: Optional[int] = None
    ack_cseq_method: Optional[str] = None
    ack_max_forwards: Optional[int] = None
    ack_route: Optional[list[SipAddress]] = None
    ack_content_type: Optional[str] = None
    ack_body: Optional[str] = None


@dataclass
class TestData:
    """
    Holds all data gathered from the pcap that is needed to run
    the test checks.
    """

    stimulus_message: Optional[Packet] = None
    expected_answer_code: Optional[int] = None

    # BCF -> ESRP ACK (the stimulus ACK)
    bcf_ack_sent: bool = False
    bcf_ack_body: Optional[str] = None

    # ESRP -> CHFE initial INVITE and CHFE final response to it
    invite_message: Optional[Packet] = None
    answer_message: Optional[Packet] = None

    # ACK of the initial INVITE (first exchange)
    ack_message: Optional[Packet] = None

    # Every INVITE (initial and re-INVITEs) with its final response and ESRP ACK
    exchanges: list[AckExchange] = field(default_factory=list)

    # Number of ESRP -> CHFE ACKs sent for the INVITE final responses
    final_response_count: int = 0
    ack_count: int = 0
    acks_per_final_response: list[int] = field(default_factory=list)

    # BCF -> ESRP BYE / CANCEL was sent
    bcf_bye_sent: bool = False
    bcf_cancel_sent: bool = False

    # CHFE 200 OK to the BYE/CANCEL sent by ESRP and ESRP ACKs sent after them
    bye_ok_count: int = 0
    acks_after_bye_ok: list[str] = field(default_factory=list)
    cancel_ok_count: int = 0
    acks_after_cancel_ok: list[str] = field(default_factory=list)


def _normalize_body(body: Optional[str]) -> str:
    return "\n".join(line.strip() for line in (body or "").splitlines() if line.strip())


def _preconditions(*conditions: tuple[bool, str]) -> dict:
    """
    Builds precondition kwargs for TestCheck from (condition, error) pairs.
    The error of the first failed condition is reported.
    """
    failed = next((error for ok, error in conditions if not ok), None)
    return {
        "precondition": failed is None,
        "precondition_error": failed or conditions[-1][1],
    }


def _timestamp(packet: Packet) -> float:
    return float(packet.sniff_timestamp)


def _build_exchange(
    label: str,
    invite: Packet,
    answer: Packet,
    ack: Optional[Packet],
) -> AckExchange:
    invite_msg = SipMessage.from_packet(invite)
    answer_msg = SipMessage.from_packet(answer)
    invite_via = invite_msg.via[0] if invite_msg.via else None
    exchange = AckExchange(
        label=label,
        ack_message=ack,
        invite_request_uri=invite_msg.request_line.uri,
        invite_branch=invite_via.branch if invite_via else None,
        invite_from=invite_msg.from_,
        invite_call_id=invite_msg.call_id,
        invite_cseq_number=invite_msg.cseq.sequence if invite_msg.cseq else None,
        invite_route=invite_msg.route,
        answer_to=answer_msg.to,
        answer_contact_uri=answer_msg.contact[0].uri if answer_msg.contact else None,
    )
    if ack is None:
        return exchange

    ack_msg = SipMessage.from_packet(ack)
    ack_via = ack_msg.via[0] if ack_msg.via else None
    exchange.ack_request_uri = ack_msg.request_line.uri
    exchange.ack_branch = ack_via.branch if ack_via else None
    exchange.ack_from = ack_msg.from_
    exchange.ack_to = ack_msg.to
    exchange.ack_call_id = ack_msg.call_id
    exchange.ack_cseq_number = ack_msg.cseq.sequence if ack_msg.cseq else None
    exchange.ack_cseq_method = ack_msg.cseq.method if ack_msg.cseq else None
    exchange.ack_max_forwards = ack_msg.max_forwards
    exchange.ack_route = ack_msg.route
    exchange.ack_content_type = (
        ack_msg.content_type.media_type if ack_msg.content_type else None
    )
    exchange.ack_body = ack_msg.body
    return exchange


def _collect_exchanges(
    msg_fetcher: PacketFetcher,
    invite_message: Packet,
    answer_message: Packet,
    call_id,
) -> list[AckExchange]:
    """
    Pairs the initial INVITE and every re-INVITE sent by ESRP to CHFE with the final
    response of CHFE and the first ESRP ACK sent for it (before the next INVITE).
    The ACK of this dialog is preferred; if there is none, the first ACK with any
    Call-ID is taken, so that a wrong Call-ID is reported by the Call-ID check
    instead of "no ACK found".
    """
    invites = [invite_message] + [
        message
        for message in msg_fetcher.get_sip_messages(
            "esrp_chfe",
            message_method=[SIPMethodEnum.INVITE],
            after_timestamp=invite_message.sniff_timestamp,
            call_id=call_id,
        )
        if message.number != invite_message.number
    ]
    exchanges = []
    for index, invite in enumerate(invites):
        next_ts = _timestamp(invites[index + 1]) if index + 1 < len(invites) else None

        def before_next_invite(packet: Packet) -> bool:
            return next_ts is None or _timestamp(packet) < next_ts

        if index == 0:
            answer = answer_message
        else:
            answer = next(
                (
                    message
                    for message in msg_fetcher.get_sip_messages(
                        "chfe_esrp",
                        after_timestamp=invite.sniff_timestamp,
                        call_id=call_id,
                        cseq_method=SIPMethodEnum.INVITE,
                    )
                    if int(getattr(message.sip, "status_code", 0) or 0) >= 200
                    and before_next_invite(message)
                ),
                None,
            )
        if answer is None:
            continue

        def first_ack(**filters) -> Optional[Packet]:
            return next(
                (
                    ack
                    for ack in msg_fetcher.get_sip_acks(
                        "esrp_chfe", after_timestamp=answer.sniff_timestamp, **filters
                    )
                    if before_next_invite(ack)
                ),
                None,
            )

        ack = first_ack(call_id=call_id) or first_ack()
        label = "initial INVITE" if index == 0 else f"re-INVITE #{index}"
        exchanges.append(_build_exchange(label, invite, answer, ack))
    return exchanges


def _collect_acks_after_ok(
    msg_fetcher: PacketFetcher,
    method,
    call_id,
    after_ts,
    before_ts=None,
) -> tuple[int, list[str]]:
    """
    Returns the number of CHFE 200 OK responses to the SIP BYE/CANCEL sent by ESRP
    and descriptions of ESRP ACKs sent to CHFE after them (and before before_ts, if given)
    """
    ok_count = 0
    acks = []
    for request in msg_fetcher.get_sip_messages(
        "esrp_chfe",
        message_method=[method],
        after_timestamp=after_ts,
        call_id=call_id,
    ):
        ok = msg_fetcher.get_first_sip(
            "chfe_esrp",
            after_timestamp=request.sniff_timestamp,
            call_id=call_id,
            status_code=SIPStatusCodeEnum.OK.value,
            cseq_method=method,
        )
        if not ok:
            continue
        ok_count += 1
        for ack in msg_fetcher.get_sip_acks(
            "esrp_chfe", after_timestamp=ok.sniff_timestamp, call_id=call_id
        ):
            if before_ts is not None and float(ack.sniff_timestamp) >= float(before_ts):
                continue
            acks.append(
                f"ACK frame {ack.number} after 200 OK to SIP {method.value} (Call-ID {call_id})"
            )
    return ok_count, acks


def get_test_parameters(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation_number: int,
) -> TestData:
    (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
    ) = get_filter_parameters(lab_config, filtering_options)

    msg_fetcher = PacketFetcher(pcap_service)
    msg_fetcher.add_route("bcf_esrp", stimulus_src_ip, stimulus_dst_ip)
    msg_fetcher.add_route("esrp_chfe", out_src_ip, out_dst_ip)

    expected_answer_code = EXPECTED_ANSWER_CODE[variation_number]
    data = {"expected_answer_code": expected_answer_code}

    # BCF to ESRP stimulus INVITE
    stimulus_message, stimulus_timestamp = msg_fetcher.get_first_sip_invite(
        "bcf_esrp", return_timestamp=True
    )
    data["stimulus_message"] = stimulus_message
    if not stimulus_message:
        return TestData(**data)

    # BCF to ESRP ACK, SDP answer of the late offer is carried in it
    bcf_ack = msg_fetcher.get_first_sip_ack(
        "bcf_esrp", after_timestamp=stimulus_timestamp
    )
    bcf_ack_msg = SipMessage.from_packet(bcf_ack) if bcf_ack else None
    data["bcf_ack_sent"] = bcf_ack_msg is not None
    data["bcf_ack_body"] = bcf_ack_msg.body if bcf_ack_msg else None

    # ESRP to CHFE INVITE
    invite_message = msg_fetcher.get_first_sip_invite(
        "esrp_chfe", after_timestamp=stimulus_timestamp
    )
    data["invite_message"] = invite_message
    invite_msg = SipMessage.from_packet(invite_message) if invite_message else None
    if not invite_msg:
        return TestData(**data)

    invite_call_id = invite_msg.call_id

    # CHFE to ESRP final response to the INVITE with the code expected for the variation
    answer_message = msg_fetcher.get_first_sip(
        "chfe_esrp",
        after_timestamp=invite_message.sniff_timestamp,
        call_id=invite_call_id,
        status_code=expected_answer_code,
        cseq_method=SIPMethodEnum.INVITE,
    )
    data["answer_message"] = answer_message
    answer_msg = SipMessage.from_packet(answer_message) if answer_message else None
    if not answer_msg:
        return TestData(**data)

    # ESRP sends one ACK per INVITE final response (2xx of the re-INVITE included);
    # counted within this dialog only
    final_responses = [
        message
        for message in msg_fetcher.get_sip_messages(
            "chfe_esrp",
            after_timestamp=invite_message.sniff_timestamp,
            call_id=invite_call_id,
            cseq_method=SIPMethodEnum.INVITE,
        )
        if int(getattr(message.sip, "status_code", 0) or 0) >= 200
    ]
    acks = msg_fetcher.get_sip_acks(
        "esrp_chfe",
        after_timestamp=invite_message.sniff_timestamp,
        call_id=invite_call_id,
    )
    data["final_response_count"] = len(final_responses)
    data["ack_count"] = len(acks)
    data["acks_per_final_response"] = [
        sum(
            1
            for ack in acks
            if SipMessage.from_packet(ack).cseq.sequence
            == SipMessage.from_packet(response).cseq.sequence
        )
        for response in final_responses
    ]

    stimulus_call_id = SipMessage.from_packet(stimulus_message).call_id

    # BYE/CANCEL answered with 200 OK: no ACK may follow it
    if variation_number == VARIATION_WITH_BYE:
        data["bcf_bye_sent"] = bool(
            msg_fetcher.get_sip_messages(
                "bcf_esrp",
                message_method=[SIPMethodEnum.BYE],
                after_timestamp=stimulus_timestamp,
                call_id=stimulus_call_id,
            )
        )
        (
            data["bye_ok_count"],
            data["acks_after_bye_ok"],
        ) = _collect_acks_after_ok(
            msg_fetcher, SIPMethodEnum.BYE, invite_call_id, stimulus_timestamp
        )

    if variation_number in VARIATIONS_WITH_CANCEL:
        data["bcf_cancel_sent"] = bool(
            msg_fetcher.get_sip_messages(
                "bcf_esrp",
                message_method=[SIPMethodEnum.CANCEL],
                after_timestamp=stimulus_timestamp,
                call_id=stimulus_call_id,
            )
        )
        (
            data["cancel_ok_count"],
            data["acks_after_cancel_ok"],
        ) = _collect_acks_after_ok(
            msg_fetcher,
            SIPMethodEnum.CANCEL,
            invite_call_id,
            stimulus_timestamp,
            before_ts=answer_message.sniff_timestamp,
        )

    # ESRP to CHFE ACK of every INVITE final response (initial INVITE and re-INVITEs)
    exchanges = _collect_exchanges(
        msg_fetcher, invite_message, answer_message, invite_call_id
    )
    data["exchanges"] = exchanges
    data["ack_message"] = exchanges[0].ack_message if exchanges else None

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Verify that ESRP sends SIP ACK to Test System CHFE after receiving the final response to SIP INVITE",
        "Verify that ESRP sends only one SIP ACK after receiving a SIP INVITE final response",
        "Verify that ESRP does not send SIP ACK after receiving 200 OK to SIP BYE",
        "Verify that ESRP does not send SIP ACK after receiving 200 OK to SIP CANCEL",
        "Verify that SIP ACK Request-URI is the URI from the Contact of the 200 OK response",
        "Verify that SIP ACK Request-URI is the same as in the corresponding SIP INVITE",
        "Verify that SIP ACK Via contains a new branch different from the SIP INVITE",
        "Verify that SIP ACK Via contains the same branch as the SIP INVITE",
        "Verify that SIP ACK 'From' matches the 'From' of the corresponding SIP INVITE",
        "Verify that SIP ACK 'To' matches the 'To' of the received response including the tag",
        "Verify that SIP ACK Call-ID matches the Call-ID of the corresponding SIP INVITE",
        "Verify that SIP ACK CSeq method is ACK",
        "Verify that SIP ACK CSeq number matches the CSeq number of the corresponding SIP INVITE",
        "Verify that SIP ACK contains a valid Max-Forwards header",
        "Verify that SIP ACK contains the exact copy of the SIP INVITE Route header",
        "Verify that SIP ACK Content-Type is application/sdp",
        "Verify that SIP ACK SDP body matches the SDP body of the ACK received from Test System BCF",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation: RunVariation,
) -> list:
    variation_number = _get_variation_number(variation)

    test_data = get_test_parameters(
        pcap_service, lab_config, filtering_options, variation_number
    )

    is_stimulus_found = bool(test_data.stimulus_message)
    is_answer_found = bool(test_data.answer_message)
    bcf_ack_found = test_data.bcf_ack_sent
    exchanges = test_data.exchanges

    # ACK for 2xx (var 1-3) is the BCF end-to-end ACK forwarded by ESRP, so it needs
    # the BCF ACK. ACK for non-2xx (var 4-5) is generated by ESRP itself within its
    # INVITE client transaction and does not depend on the BCF ACK.
    bcf_ack_required = variation_number in VARIATIONS_ACK_FOR_2XX
    ack_preconditions = _preconditions(
        (is_stimulus_found, NOT_RUN_NO_STIMULUS),
        (bcf_ack_found or not bcf_ack_required, NOT_RUN_NO_ACK),
        (is_answer_found, NOT_RUN_NO_ANSWER_FROM_CHFE),
    )

    check_list = [
        TestCheck(
            test_name="Verify that ESRP sends SIP ACK to Test System CHFE after receiving the final response to SIP INVITE",
            **ack_preconditions,
            test_method=check_ack_sent,
            test_params={"exchanges": exchanges},
        ),
        TestCheck(
            test_name="Verify that ESRP sends only one SIP ACK after receiving a SIP INVITE final response",
            **ack_preconditions,
            test_method=is_data_present,
            test_params={
                "test_data": test_data.ack_count == test_data.final_response_count
                and all(count == 1 for count in test_data.acks_per_final_response),
                "error": (
                    "FAILED -> ESRP must send exactly one SIP ACK per final response. "
                    f"Final responses: {test_data.final_response_count}, "
                    f"ACKs sent: {test_data.ack_count}, "
                    f"ACKs per final response: {test_data.acks_per_final_response}"
                ),
            },
        ),
    ]

    # The check runs only when CHFE answered the BYE/CANCEL of ESRP with 200 OK,
    # otherwise there is nothing to verify (NOT RUN instead of an empty PASS)
    if variation_number == VARIATION_WITH_BYE:
        check_list.append(
            TestCheck(
                test_name="Verify that ESRP does not send SIP ACK after receiving 200 OK to SIP BYE",
                **_preconditions(
                    (is_stimulus_found, NOT_RUN_NO_STIMULUS),
                    (test_data.bcf_bye_sent, NOT_RUN_NO_SIP_BYE),
                    (test_data.bye_ok_count > 0, NOT_RUN_NO_BYE_OK),
                ),
                test_method=is_data_present,
                test_params={
                    "test_data": not test_data.acks_after_bye_ok,
                    "error": (
                        "FAILED -> ESRP sent SIP ACK after receiving 200 OK to SIP BYE:\n"
                        + "\n".join(test_data.acks_after_bye_ok)
                    ),
                },
            )
        )

    if variation_number in VARIATIONS_WITH_CANCEL:
        check_list.append(
            TestCheck(
                test_name="Verify that ESRP does not send SIP ACK after receiving 200 OK to SIP CANCEL",
                **_preconditions(
                    (is_stimulus_found, NOT_RUN_NO_STIMULUS),
                    (test_data.bcf_cancel_sent, NOT_RUN_NO_SIP_CANCEL),
                    (test_data.cancel_ok_count > 0, NOT_RUN_NO_CANCEL_OK),
                ),
                test_method=is_data_present,
                test_params={
                    "test_data": not test_data.acks_after_cancel_ok,
                    "error": (
                        "FAILED -> ESRP sent SIP ACK after receiving 200 OK to SIP CANCEL:\n"
                        + "\n".join(test_data.acks_after_cancel_ok)
                    ),
                },
            )
        )

    # Variations 1-3 (200 OK): ACK is a separate transaction
    # Variations 4-5 (487/486): ACK is part of the INVITE client transaction
    # Header checks cover the ACK of every INVITE (initial INVITE and re-INVITE)
    if variation_number in VARIATIONS_ACK_FOR_2XX:
        check_list.extend(
            [
                TestCheck(
                    test_name="Verify that SIP ACK Request-URI is the URI from the Contact of the 200 OK response",
                    **ack_preconditions,
                    test_method=check_exchanges_the_same,
                    test_params={
                        "exchanges": exchanges,
                        "expected": "answer_contact_uri",
                        "actual": "ack_request_uri",
                    },
                ),
                TestCheck(
                    test_name="Verify that SIP ACK Via contains a new branch different from the SIP INVITE",
                    **ack_preconditions,
                    test_method=check_ack_new_branch,
                    test_params={"exchanges": exchanges},
                ),
            ]
        )
    elif variation_number in VARIATIONS_ACK_FOR_NON_2XX:
        check_list.extend(
            [
                TestCheck(
                    test_name="Verify that SIP ACK Request-URI is the same as in the corresponding SIP INVITE",
                    **ack_preconditions,
                    test_method=check_exchanges_the_same,
                    test_params={
                        "exchanges": exchanges,
                        "expected": "invite_request_uri",
                        "actual": "ack_request_uri",
                    },
                ),
                TestCheck(
                    test_name="Verify that SIP ACK Via contains the same branch as the SIP INVITE",
                    **ack_preconditions,
                    test_method=check_exchanges_the_same,
                    test_params={
                        "exchanges": exchanges,
                        "expected": "invite_branch",
                        "actual": "ack_branch",
                    },
                ),
            ]
        )

    check_list.extend(
        [
            TestCheck(
                test_name="Verify that SIP ACK 'From' matches the 'From' of the corresponding SIP INVITE",
                **ack_preconditions,
                test_method=check_exchanges_the_same,
                test_params={
                    "exchanges": exchanges,
                    "expected": "invite_from",
                    "actual": "ack_from",
                },
            ),
            TestCheck(
                test_name="Verify that SIP ACK 'To' matches the 'To' of the received response including the tag",
                **ack_preconditions,
                test_method=check_exchanges_the_same,
                test_params={
                    "exchanges": exchanges,
                    "expected": "answer_to",
                    "actual": "ack_to",
                },
            ),
            TestCheck(
                test_name="Verify that SIP ACK Call-ID matches the Call-ID of the corresponding SIP INVITE",
                **ack_preconditions,
                test_method=check_exchanges_the_same,
                test_params={
                    "exchanges": exchanges,
                    "expected": "invite_call_id",
                    "actual": "ack_call_id",
                },
            ),
            TestCheck(
                test_name="Verify that SIP ACK CSeq method is ACK",
                **ack_preconditions,
                test_method=check_ack_cseq_method,
                test_params={"exchanges": exchanges},
            ),
            TestCheck(
                test_name="Verify that SIP ACK CSeq number matches the CSeq number of the corresponding SIP INVITE",
                **ack_preconditions,
                test_method=check_exchanges_the_same,
                test_params={
                    "exchanges": exchanges,
                    "expected": "invite_cseq_number",
                    "actual": "ack_cseq_number",
                },
            ),
            TestCheck(
                test_name="Verify that SIP ACK contains a valid Max-Forwards header",
                **ack_preconditions,
                test_method=check_ack_max_forwards,
                test_params={"exchanges": exchanges},
            ),
        ]
    )

    # (optional) ACK for non-2xx must copy the INVITE Route header, if the INVITE has one
    if variation_number in VARIATIONS_ACK_FOR_NON_2XX and any(
        e.invite_route for e in exchanges
    ):
        check_list.append(
            TestCheck(
                test_name="Verify that SIP ACK contains the exact copy of the SIP INVITE Route header",
                **ack_preconditions,
                test_method=check_exchanges_the_same,
                test_params={
                    "exchanges": exchanges,
                    "expected": "invite_route",
                    "actual": "ack_route",
                },
            )
        )

    # Late offer: SDP answer is carried in the ACK and forwarded unchanged
    if variation_number == VARIATION_LATE_OFFER:
        first_ack = exchanges[0] if exchanges else None
        check_list.extend(
            [
                TestCheck(
                    test_name="Verify that SIP ACK Content-Type is application/sdp",
                    **ack_preconditions,
                    test_method=is_test_data_the_same,
                    test_params={
                        "expected_data": "application/sdp",
                        "actual_data": (
                            first_ack.ack_content_type.lower()
                            if first_ack and first_ack.ack_content_type
                            else None
                        ),
                    },
                ),
                TestCheck(
                    test_name="Verify that SIP ACK SDP body matches the SDP body of the ACK received from Test System BCF",
                    **_preconditions(
                        (is_stimulus_found, NOT_RUN_NO_STIMULUS),
                        (bcf_ack_found, NOT_RUN_NO_ACK),
                        (is_answer_found, NOT_RUN_NO_ANSWER_FROM_CHFE),
                        (bool(test_data.bcf_ack_body), NOT_RUN_NO_BCF_SDP_ANSWER),
                    ),
                    test_method=is_test_data_the_same,
                    test_params={
                        "expected_data": _normalize_body(test_data.bcf_ack_body),
                        "actual_data": _normalize_body(
                            first_ack.ack_body if first_ack else None
                        ),
                    },
                ),
            ]
        )

    return check_list
