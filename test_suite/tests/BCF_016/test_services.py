from dataclasses import dataclass, field

from pyshark.packet.packet import Packet

from checks.general.checks import is_data_present, is_test_data_the_same
from checks.http.checks import validate_response_code
from checks.jws.checks import (
    is_valid_algorithm,
    validate_jws_payload_serialization_format,
)
from services.aux_services.json_services import get_json, has_x5u
from services.aux_services.message_services import (
    get_http_messages_by_log_event_type,
)
from services.config.types.run_config import MessageFilter, RunVariation
from services.messages.http.http_message import HttpMessage
from services.messages.packet_fetcher import PacketFetcher
from services.messages.sip.sip_message import SipMessage
from services.pcap_service import PcapCaptureService
from services.config.types.lab_config import LabConfig

from services.test_services.errors.var_not_found_error import VariationNotFoundError
from services.test_services.test_assessment_service import TestCheck
from tests.BCF_016.constants import VARIATIONS
from tests.BCF_016.constants import (
    NOT_RUN,
    EVENT_TYPE,
)
from tests.BCF_016.variations.param_filter_var_one import (
    get_filter_parameters_var_one,
)
from tests.BCF_016.variations.param_filter_var_other import (
    get_filter_parameters_var_other,
)


def _get_variation_number(variation_name: str) -> int:
    if variation_name not in VARIATIONS:
        raise VariationNotFoundError(
            f"Unknown variation name: '{variation_name}'\n"
            f"Expected variation names by Test Case: '{VARIATIONS}'"
        )
    return VARIATIONS[variation_name]


@dataclass
class TestData:
    """
    Holds all data gathered from the pcap that is needed to run
    the test checks.
    """

    stimulus_message: Packet | None = None
    key_filepath: str | None = None
    cert_filepath: str | None = None
    bcf_logger_http_posts: list[Packet] = field(default_factory=list)
    event_message: Packet | None = None
    bcf_logger_event_jws: dict | None = None
    event_message_body_content_body: str | None = None

    bcf_ps_get_request: Packet | None = None
    ps_bcf_get_response: Packet | None = None
    expected_response_code: str | None = None
    bcf_esrp_response: Packet | None = None
    bcf_esrp_response_code: str | None = None
    bcf_esrp_notify: Packet | None = None
    bcf_esrp_notify_event: str | None = None
    expected_event: str | None = None


def get_test_parameters_var_one(
    pcap_service: PcapCaptureService,
    filtering_data: tuple,
):

    (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
        key_filepath,
        cert_filepath,
        response_status_code,
    ) = filtering_data

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("osp_bcf", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("bcf_logger", out_src_ip, out_dst_ip)

    data: dict = {"key_filepath": key_filepath, "cert_filepath": cert_filepath}

    # Get OSP to BCF stimulus message
    stimulus_message, stimulus_ts = fetcher.get_first_sip_invite(
        "osp_bcf", return_timestamp=True
    )

    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    # Get Stimulus CallId
    stimulus_msg = SipMessage.from_packet(stimulus_message)
    stimulus_call_id = stimulus_msg.call_id

    # Get first CallSignalingMessageLogEvent message and JWS
    bcf_logger_http_posts = fetcher.get_http_messages(
        "bcf_logger", after_timestamp=stimulus_ts
    )
    if not bcf_logger_http_posts:
        return TestData(**data)

    event_matched_http_messages = get_http_messages_by_log_event_type(
        bcf_logger_http_posts, EVENT_TYPE, call_id=stimulus_call_id
    )

    event_message = (
        event_matched_http_messages[0] if event_matched_http_messages else None
    )
    data["event_message"] = event_message

    if event_message:
        event_message_body_content_body = HttpMessage.from_packet(event_message).body
        data["event_message_body_content_body"] = event_message_body_content_body

        data["bcf_logger_event_jws"] = get_json(event_message_body_content_body)

    return TestData(**data)


def get_test_parameters_var_other(
    pcap_service: PcapCaptureService,
    filtering_data: tuple,
):
    (
        stimulus_src_ip,
        stimulus_dst_ip,
        other_src_ip,
        other_dst_ip,
        stimulus_header_contains,
        other_header_contains,
        response_status_code,
    ) = filtering_data

    data: dict = {
        "expected_response_code": response_status_code,
        "expected_event": stimulus_header_contains,
    }

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("esrp_bcf", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("bcf_ps", other_src_ip, other_dst_ip)

    # Get ESRP to BCF stimulus message
    stimulus_message, stimulus_ts = fetcher.get_first_sip_subscribe(
        "esrp_bcf", return_timestamp=True
    )

    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    # Get Stimulus CallId
    stimulus_msg = SipMessage.from_packet(stimulus_message)
    stimulus_call_id = stimulus_msg.call_id

    # Get BCF to PS request and PS to BCF response
    bcf_ps_get_request, bcf_ps_get_request_ts = fetcher.get_first_http_get(
        "bcf_ps", url_contains=other_header_contains, return_timestamp=True
    )
    data["bcf_ps_get_request"] = bcf_ps_get_request

    if bcf_ps_get_request:
        ps_bcf_get_response = fetcher.get_http_response_for(
            "ps_bcf", bcf_ps_get_request
        )
        data["ps_bcf_get_response"] = ps_bcf_get_response

    # Get BCF to ESRP response and response code
    bcf_esrp_response_message, bcf_esrp_response_message_ts = fetcher.get_first_sip(
        "bcf_esrp",
        after_timestamp=stimulus_ts,
        call_id=stimulus_call_id,
        return_timestamp=True,
    )

    data["bcf_esrp_response"] = bcf_esrp_response_message
    bcf_esrp_response_msg = (
        SipMessage.from_packet(bcf_esrp_response_message)
        if bcf_esrp_response_message
        else None
    )
    data["bcf_esrp_response_code"] = (
        str(bcf_esrp_response_msg.status_code) if bcf_esrp_response_msg else None
    )

    # Get BCF to ESRP NOTIFY message and Event field data
    bcf_esrp_notify_message = fetcher.get_first_sip_notify(
        "bcf_esrp",
        after_timestamp=bcf_esrp_response_message_ts,
        call_id=stimulus_call_id,
    )
    data["bcf_esrp_notify"] = bcf_esrp_notify_message
    bcf_esrp_notify_msg = (
        SipMessage.from_packet(bcf_esrp_notify_message)
        if bcf_esrp_notify_message
        else None
    )
    data["bcf_esrp_notify_event"] = (
        bcf_esrp_notify_msg.event if bcf_esrp_notify_msg else None
    )

    return TestData(**data)


def get_test_names() -> list:
    return [
        # Variation 1
        "Verify BCF to Logging Service HTTP POST with 'CallSignalingMessageLogEvent' is present",
        "Verify BCF to Logging Service HTTP POST body is a JWS JSON object",
        "Verify JWS 'alg' is 'EdDSA' for signed and 'none' for unsigned JWS",
        "Verify JWS flattened serialization, signature and certificates",
        # Variations 2 and 3
        "Verify BCF to Policy Store HTTP GET ElementState policy request is present",
        "Verify Policy Store to BCF HTTP response is present",
        "Verify BCF to ESRP SIP SUBSCRIBE response is present",
        "Verify BCF to ESRP SIP SUBSCRIBE response status code after rejected policy",
        "Verify BCF to ESRP SIP SUBSCRIBE response status code is 200",
        "Verify BCF to ESRP SIP NOTIFY is present with expected Event value",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    run_variation: RunVariation,
) -> list:

    variation_number = _get_variation_number(run_variation.name)

    tests_list = []

    def precondition_error(stimulus_present: bool, bcf_error: str) -> str:
        """
        No stimulus from the test system -> NOT RUN.
        Stimulus present but BCF (IUT) did not send the expected data -> FAILED.
        """
        return NOT_RUN if not stimulus_present else bcf_error

    # Variation 1: Logging with JWS
    if variation_number == 1:
        filtering_data = get_filter_parameters_var_one(lab_config, filtering_options)
        test_data = get_test_parameters_var_one(pcap_service, filtering_data)

        has_stimulus = test_data.stimulus_message is not None
        has_event = has_stimulus and test_data.event_message is not None
        has_jws = has_event and isinstance(test_data.bcf_logger_event_jws, dict)

        no_event_error = "FAILED -> BCF to Logging Service HTTP POST with 'CallSignalingMessageLogEvent' not found"
        no_jws_error = (
            "FAILED -> No JWS found: BCF to Logging Service HTTP POST with "
            "'CallSignalingMessageLogEvent' is missing or its body is not a JSON object"
        )

        tests_list.extend(
            [
                TestCheck(
                    test_name="Verify BCF to Logging Service HTTP POST with 'CallSignalingMessageLogEvent' is present",
                    test_method=is_data_present,
                    precondition=has_stimulus,
                    precondition_error=NOT_RUN,
                    test_params={
                        "test_data": has_event,
                        "error": no_event_error,
                    },
                ),
                TestCheck(
                    test_name="Verify BCF to Logging Service HTTP POST body is a JWS JSON object",
                    test_method=is_data_present,
                    precondition=has_event,
                    precondition_error=precondition_error(has_stimulus, no_event_error),
                    test_params={
                        "test_data": has_jws,
                        "error": "FAILED -> BCF to Logging Service HTTP POST body is not a JSON object",
                    },
                ),
                TestCheck(
                    test_name="Verify JWS 'alg' is 'EdDSA' for signed and 'none' for unsigned JWS",
                    test_method=is_data_present,
                    precondition=has_jws,
                    precondition_error=precondition_error(has_stimulus, no_jws_error),
                    test_params={
                        "test_data": is_valid_algorithm(
                            test_data.event_message_body_content_body
                        ),
                        "error": "FAILED -> JWS protected header 'alg' is invalid or does not match the signature",
                    },
                ),
                TestCheck(
                    test_name="Verify JWS flattened serialization, signature and certificates",
                    test_method=validate_jws_payload_serialization_format,
                    precondition=has_jws,
                    precondition_error=precondition_error(has_stimulus, no_jws_error),
                    test_params={
                        "content_body": test_data.event_message_body_content_body,
                        "json_body": test_data.bcf_logger_event_jws,
                        "cert_filepath": test_data.cert_filepath,
                        "key_filepath": test_data.key_filepath,
                        "check_x5t": has_x5u(test_data.bcf_logger_event_jws),
                    },
                ),
            ]
        )
        return tests_list

    # Variations 2 and 3: ElementState policy
    filtering_data = get_filter_parameters_var_other(lab_config, filtering_options)
    test_data = get_test_parameters_var_other(pcap_service, filtering_data)

    has_stimulus = test_data.stimulus_message is not None
    has_ps_request = has_stimulus and test_data.bcf_ps_get_request is not None
    has_response = has_stimulus and test_data.bcf_esrp_response is not None

    no_response_error = "FAILED -> BCF to ESRP SIP SUBSCRIBE response not found"

    tests_list.extend(
        [
            TestCheck(
                test_name="Verify BCF to Policy Store HTTP GET ElementState policy request is present",
                test_method=is_data_present,
                precondition=has_stimulus,
                precondition_error=NOT_RUN,
                test_params={
                    "test_data": has_ps_request,
                    "error": "FAILED -> BCF to Policy Store HTTP GET ElementState policy request not found",
                },
            ),
            TestCheck(
                test_name="Verify Policy Store to BCF HTTP response is present",
                test_method=is_data_present,
                precondition=has_ps_request,
                precondition_error=precondition_error(
                    has_stimulus,
                    "NOT RUN -> No BCF to Policy Store HTTP GET request found, "
                    "Policy Store response cannot be verified",
                ),
                test_params={
                    "test_data": test_data.ps_bcf_get_response is not None,
                    "error": "NOT RUN -> Policy Store to BCF HTTP response not found",
                },
            ),
            TestCheck(
                test_name="Verify BCF to ESRP SIP SUBSCRIBE response is present",
                test_method=is_data_present,
                precondition=has_stimulus,
                precondition_error=NOT_RUN,
                test_params={
                    "test_data": has_response,
                    "error": no_response_error,
                },
            ),
        ]
    )

    # Variation 2: Incorrect algorithm (RSA) -> BCF rejects policy with related code
    if variation_number == 2:
        tests_list.append(
            TestCheck(
                test_name="Verify BCF to ESRP SIP SUBSCRIBE response status code after rejected policy",
                test_method=validate_response_code,
                precondition=has_response,
                precondition_error=precondition_error(has_stimulus, no_response_error),
                test_params={
                    "expected_response_code": test_data.expected_response_code,
                    "response_code": test_data.bcf_esrp_response_code,
                },
            )
        )

    # Variation 3: Correct algorithm (EdDSA) -> BCF applies policy
    if variation_number == 3:
        has_notify = has_stimulus and test_data.bcf_esrp_notify is not None

        tests_list.extend(
            [
                TestCheck(
                    test_name="Verify BCF to ESRP SIP SUBSCRIBE response status code is 200",
                    test_method=validate_response_code,
                    precondition=has_response,
                    precondition_error=precondition_error(
                        has_stimulus, no_response_error
                    ),
                    test_params={
                        "expected_response_code": test_data.expected_response_code,
                        "response_code": test_data.bcf_esrp_response_code,
                    },
                ),
                TestCheck(
                    test_name="Verify BCF to ESRP SIP NOTIFY is present with expected Event value",
                    test_method=is_test_data_the_same,
                    precondition=has_notify,
                    precondition_error=precondition_error(
                        has_stimulus, "FAILED -> BCF to ESRP SIP NOTIFY not found"
                    ),
                    test_params={
                        "expected_data": test_data.expected_event,
                        "actual_data": test_data.bcf_esrp_notify_event,
                    },
                ),
            ]
        )

    return tests_list
