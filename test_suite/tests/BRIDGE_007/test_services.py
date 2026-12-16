from dataclasses import dataclass
from itertools import chain

from pyshark.packet.packet import Packet

from checks.general.checks import is_test_data_the_same, is_data_present
from checks.http.checks import validate_response_code
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import MessageFilter, RunVariation
from services.messages.packet_fetcher import PacketFetcher
from services.messages.sip.sip_message import SipMessage
from services.pcap_service import PcapCaptureService
from services.test_services.test_assessment_service import TestCheck
from tests.BRIDGE_007.constants import (
    FAILED_NO_CHFE2_INVITE,
    FAILED_NO_FINAL_NOTIFY,
    FAILED_NO_REFER_RESPONSE,
    NOT_RUN,
    NOT_RUN_NO_CHFE2_OK,
    NOT_RUN_NO_REFER,
    NOT_RUN_NO_REFER_TO,
    REFER_EVENT,
    SIPFRAG_CONTENT_TYPE,
    SIPFRAG_OK,
    SIPFRAG_TRYING,
    SUBSCRIPTION_STATE_ACTIVE,
    SUBSCRIPTION_STATE_TERMINATED,
)


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter], variation
) -> tuple[str, str, str, str, str | list[str], str | list[str]]:
    """
    Retrieve required filtering params to work with the pcap file
    :param lab_config: LabConfig instance
    :param filtering_options: list of MessageFilter
        (stimulus: CHFE -> BRIDGE, output: BRIDGE -> CHFE-2)
    :param variation: RunVariation instance
    :return: Tuple (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip,
        stimulus_response_status_code, output_response_status_code)
    """
    messages_by_type = {m.message_type: m for m in (filtering_options or [])}
    stimulus = messages_by_type.get(FilterMessageType.STIMULUS)
    output = messages_by_type.get(FilterMessageType.OUTPUT)

    if not (stimulus and output):
        raise WrongConfigurationError(
            "Stimulus and output messages must be provided in filtering options"
        )

    interfaces = list(chain.from_iterable(e.interfaces for e in lab_config.entities))
    ip_by_interface = {iface.name: iface.ip for iface in interfaces}

    stimulus_src_ip = ip_by_interface.get(stimulus.src_interface)
    stimulus_dst_ip = ip_by_interface.get(stimulus.dst_interface)
    out_src_ip = ip_by_interface.get(output.src_interface)
    out_dst_ip = ip_by_interface.get(output.dst_interface)

    if None in (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip):
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    stimulus_response_status_code = stimulus.response_status_code
    output_response_status_code = output.response_status_code

    if not stimulus_response_status_code or not output_response_status_code:
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "response_status_code values"
        )

    return (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
        stimulus_response_status_code,
        output_response_status_code,
    )


@dataclass
class TestData:
    refer_expected_response_code: str | list[str] | None = None
    chfe2_expected_response_code: str | list[str] | None = None
    stimulus_message: Packet | None = None
    refer: Packet | None = None
    refer_to_uri: str | None = None
    refer_response: Packet | None = None
    refer_response_code: str | None = None
    initial_notify: Packet | None = None
    initial_notify_event: str | None = None
    initial_notify_content_type: str | None = None
    initial_notify_subscription_state: str | None = None
    initial_notify_body: str | None = None
    chfe2_invite: Packet | None = None
    chfe2_invite_request_uri: str | None = None
    chfe2_ok: Packet | None = None
    final_notify: Packet | None = None
    final_notify_event: str | None = None
    final_notify_content_type: str | None = None
    final_notify_subscription_state: str | None = None
    final_notify_body: str | None = None


def _get_notify_fields(packet: Packet | None, prefix: str) -> dict:
    """
    Fields of a SIP NOTIFY checked by the test, as TestData keys with the given prefix
    ('initial_notify' / 'final_notify').
    """
    if packet is None:
        return {}

    message = SipMessage.from_packet(packet)
    content_type = message.content_type
    subscription_state = message.subscription_state

    return {
        f"{prefix}_event": message.event,
        f"{prefix}_content_type": content_type.media_type if content_type else None,
        f"{prefix}_subscription_state": (
            subscription_state.state if subscription_state else None
        ),
        f"{prefix}_body": message.body,
    }


def get_test_parameters(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation: RunVariation,
):
    (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
        refer_expected_response_code,
        chfe2_expected_response_code,
    ) = get_filter_parameters(lab_config, filtering_options, variation)

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("chfe_bridge", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("bridge_chfe2", out_src_ip, out_dst_ip)

    data: dict = {
        "refer_expected_response_code": refer_expected_response_code,
        "chfe2_expected_response_code": chfe2_expected_response_code,
    }

    # --- Step 1: CHFE creates and joins the conference (stimulus 1) ---------------

    stimulus_message, stimulus_ts = fetcher.get_first_sip_invite(
        "chfe_bridge", return_timestamp=True
    )
    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    # --- Step 2: CHFE asks BRIDGE to invite CHFE-2 (stimulus 2) -------------------

    refer_message, refer_message_ts = fetcher.get_first_sip_refer(
        "chfe_bridge", after_timestamp=stimulus_ts, return_timestamp=True
    )
    data["refer"] = refer_message

    if not refer_message:
        return TestData(**data)

    refer_msg = SipMessage.from_packet(refer_message)
    refer_call_id = refer_msg.call_id
    data["refer_to_uri"] = refer_msg.refer_to[0].uri if refer_msg.refer_to else None

    # --- Step 3: BRIDGE accepts the REFER -----------------------------------------

    refer_response = fetcher.get_first_sip(
        "bridge_chfe",
        after_timestamp=refer_message_ts,
        call_id=refer_call_id,
        cseq_method="REFER",
    )
    data["refer_response"] = refer_response
    data["refer_response_code"] = (
        str(SipMessage.from_packet(refer_response).status_code)
        if refer_response
        else None
    )

    # --- Step 4: optional initial NOTIFY -----------------------------------------

    initial_notify = fetcher.get_first_sip_notify(
        "bridge_chfe",
        after_timestamp=refer_message_ts,
        call_id=refer_call_id,
        subscription_state=SUBSCRIPTION_STATE_ACTIVE,
    )
    data["initial_notify"] = initial_notify
    data.update(_get_notify_fields(initial_notify, "initial_notify"))

    # --- Step 5: BRIDGE invites CHFE-2 --------------------------------------------

    chfe2_invite, chfe2_invite_ts = fetcher.get_first_sip_invite(
        "bridge_chfe2", after_timestamp=refer_message_ts, return_timestamp=True
    )
    data["chfe2_invite"] = chfe2_invite

    if not chfe2_invite:
        return TestData(**data)

    chfe2_invite_msg = SipMessage.from_packet(chfe2_invite)
    data["chfe2_invite_request_uri"] = chfe2_invite_msg.request_line.uri

    # --- Step 6: CHFE-2 answers the INVITE ----------------------------------------

    chfe2_ok, chfe2_ok_ts = fetcher.get_first_sip(
        "chfe2_bridge",
        after_timestamp=chfe2_invite_ts,
        call_id=chfe2_invite_msg.call_id,
        cseq_method="INVITE",
        status_code=chfe2_expected_response_code,
        return_timestamp=True,
    )

    data["chfe2_ok"] = chfe2_ok

    if not chfe2_ok:
        return TestData(**data)

    # --- Step 7: final NOTIFY after CHFE-2 200 OK ---------------------------------

    final_notify = fetcher.get_first_sip_notify(
        "bridge_chfe",
        after_timestamp=chfe2_ok_ts,
        call_id=refer_call_id,
        subscription_state=SUBSCRIPTION_STATE_TERMINATED,
    )
    data["final_notify"] = final_notify
    data.update(_get_notify_fields(final_notify, "final_notify"))

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Verify BRIDGE answers SIP REFER from CHFE with SIP 200 OK",
        # Optional SIP NOTIFY
        "Verify SIP NOTIFY after SIP REFER contains 'Event' header field with value 'refer'",
        "Verify SIP NOTIFY after SIP REFER contains 'Content-Type' header field set to 'message/sipfrag'",
        "Verify SIP NOTIFY after SIP REFER contains 'Subscription-State' header field with value 'active'",
        "Verify SIP NOTIFY after SIP REFER contains message body with '100 Trying'",
        "Verify BRIDGE sends SIP INVITE to CHFE-2 with Request-URI from the 'Refer-To' header field of SIP REFER",
        "Verify BRIDGE sends final SIP NOTIFY to CHFE after SIP 200 OK from CHFE-2",
        "Verify final SIP NOTIFY contains 'Event' header field with value 'refer'",
        "Verify final SIP NOTIFY contains 'Content-Type' header field set to 'message/sipfrag'",
        "Verify final SIP NOTIFY contains 'Subscription-State' header field with value 'terminated'",
        "Verify final SIP NOTIFY contains message body with '200 OK'",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation: RunVariation,
) -> list:
    test_data = get_test_parameters(
        pcap_service, lab_config, filtering_options, variation
    )

    # Test system (CHFE, CHFE-2) messages: missing -> NOT RUN
    # BRIDGE (IUT) messages: missing -> FAILED
    has_stimulus = test_data.stimulus_message is not None
    has_refer = has_stimulus and test_data.refer is not None
    has_refer_to = has_refer and bool(test_data.refer_to_uri)
    has_refer_response = has_refer and test_data.refer_response is not None
    has_initial_notify = has_refer and test_data.initial_notify is not None
    has_chfe2_invite = has_refer and test_data.chfe2_invite is not None
    has_chfe2_ok = has_chfe2_invite and test_data.chfe2_ok is not None
    has_final_notify = has_chfe2_ok and test_data.final_notify is not None

    def precondition_error(conditions: list[tuple[bool, str]]) -> str:
        """Error of the first unmet condition, in order."""
        return next((error for met, error in conditions if not met), "")

    refer_response_conditions = [
        (has_stimulus, NOT_RUN),
        (has_refer, NOT_RUN_NO_REFER),
        (has_refer_response, FAILED_NO_REFER_RESPONSE),
    ]
    chfe2_invite_conditions = [
        (has_stimulus, NOT_RUN),
        (has_refer, NOT_RUN_NO_REFER),
        (has_refer_to, NOT_RUN_NO_REFER_TO),
        (has_chfe2_invite, FAILED_NO_CHFE2_INVITE),
    ]
    final_notify_present_conditions = [
        (has_stimulus, NOT_RUN),
        (has_refer, NOT_RUN_NO_REFER),
        (has_chfe2_invite, FAILED_NO_CHFE2_INVITE),
        (has_chfe2_ok, NOT_RUN_NO_CHFE2_OK),
    ]
    final_notify_field_conditions = [
        *final_notify_present_conditions,
        (has_final_notify, FAILED_NO_FINAL_NOTIFY),
    ]
    final_notify_fields = {
        "precondition": has_final_notify,
        "precondition_error": precondition_error(final_notify_field_conditions),
    }

    # --- BRIDGE accepts the REFER -------------------------------------------------

    check_list = [
        TestCheck(
            test_name="Verify BRIDGE answers SIP REFER from CHFE with SIP 200 OK",
            test_method=validate_response_code,
            precondition=has_refer_response,
            precondition_error=precondition_error(refer_response_conditions),
            test_params={
                "expected_response_code": test_data.refer_expected_response_code,
                "response_code": test_data.refer_response_code,
            },
        ),
    ]

    # --- Optional initial NOTIFY, checked only if BRIDGE sent it -------------------

    if has_initial_notify:
        check_list.extend(
            [
                TestCheck(
                    test_name="Verify SIP NOTIFY after SIP REFER contains 'Event' header field with value 'refer'",
                    test_method=is_test_data_the_same,
                    test_params={
                        "expected_data": REFER_EVENT,
                        "actual_data": test_data.initial_notify_event,
                    },
                ),
                TestCheck(
                    test_name="Verify SIP NOTIFY after SIP REFER contains 'Content-Type' header field set to 'message/sipfrag'",
                    test_method=is_test_data_the_same,
                    test_params={
                        "expected_data": SIPFRAG_CONTENT_TYPE,
                        "actual_data": test_data.initial_notify_content_type,
                    },
                ),
                TestCheck(
                    test_name="Verify SIP NOTIFY after SIP REFER contains 'Subscription-State' header field with value 'active'",
                    test_method=is_test_data_the_same,
                    test_params={
                        "expected_data": SUBSCRIPTION_STATE_ACTIVE,
                        "actual_data": test_data.initial_notify_subscription_state,
                    },
                ),
                TestCheck(
                    test_name="Verify SIP NOTIFY after SIP REFER contains message body with '100 Trying'",
                    test_method=is_data_present,
                    test_params={
                        "test_data": SIPFRAG_TRYING
                        in (test_data.initial_notify_body or ""),
                        "error": (
                            f"FAILED -> SIP NOTIFY message body does not contain '{SIPFRAG_TRYING}'. "
                            f"Actual body: {test_data.initial_notify_body!r}"
                        ),
                    },
                ),
            ]
        )

    # --- BRIDGE invites CHFE-2 ----------------------------------------------------

    check_list.append(
        TestCheck(
            test_name="Verify BRIDGE sends SIP INVITE to CHFE-2 with Request-URI from the 'Refer-To' header field of SIP REFER",
            test_method=is_test_data_the_same,
            precondition=has_refer_to and has_chfe2_invite,
            precondition_error=precondition_error(chfe2_invite_conditions),
            test_params={
                "expected_data": test_data.refer_to_uri,
                "actual_data": test_data.chfe2_invite_request_uri,
            },
        )
    )

    # --- Final NOTIFY after CHFE-2 200 OK -----------------------------------------

    check_list.extend(
        [
            TestCheck(
                test_name="Verify BRIDGE sends final SIP NOTIFY to CHFE after SIP 200 OK from CHFE-2",
                test_method=is_data_present,
                precondition=has_chfe2_ok,
                precondition_error=precondition_error(final_notify_present_conditions),
                test_params={
                    "test_data": has_final_notify,
                    "error": FAILED_NO_FINAL_NOTIFY,
                },
            ),
            TestCheck(
                test_name="Verify final SIP NOTIFY contains 'Event' header field with value 'refer'",
                test_method=is_test_data_the_same,
                **final_notify_fields,
                test_params={
                    "expected_data": REFER_EVENT,
                    "actual_data": test_data.final_notify_event,
                },
            ),
            TestCheck(
                test_name="Verify final SIP NOTIFY contains 'Content-Type' header field set to 'message/sipfrag'",
                test_method=is_test_data_the_same,
                **final_notify_fields,
                test_params={
                    "expected_data": SIPFRAG_CONTENT_TYPE,
                    "actual_data": test_data.final_notify_content_type,
                },
            ),
            TestCheck(
                test_name="Verify final SIP NOTIFY contains 'Subscription-State' header field with value 'terminated'",
                test_method=is_test_data_the_same,
                **final_notify_fields,
                test_params={
                    "expected_data": SUBSCRIPTION_STATE_TERMINATED,
                    "actual_data": test_data.final_notify_subscription_state,
                },
            ),
            TestCheck(
                test_name="Verify final SIP NOTIFY contains message body with '200 OK'",
                test_method=is_data_present,
                **final_notify_fields,
                test_params={
                    "test_data": SIPFRAG_OK in (test_data.final_notify_body or ""),
                    "error": (
                        f"FAILED -> Final SIP NOTIFY message body does not contain '{SIPFRAG_OK}'. "
                        f"Actual body: {test_data.final_notify_body!r}"
                    ),
                },
            ),
        ]
    )

    return check_list
