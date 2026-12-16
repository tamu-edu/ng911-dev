from dataclasses import dataclass
from typing import Optional

from pyshark.packet.packet import Packet

from checks.http.checks import validate_response_code
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import MessageFilter, RunVariation
from services.messages.http.http_message import HttpMessage
from services.messages.packet_fetcher import PacketFetcher
from services.pcap_service import PcapCaptureService
from services.test_services.test_assessment_service import TestCheck
from tests.PS_019.constants import (
    FAILED_NO_SETUP_POST_RESPONSE,
    NOT_RUN,
    NOT_RUN_NO_SETUP_POST,
    NOT_RUN_SETUP_POST_REJECTED,
    NO_PS_RESPONSE,
    POLICIES_URL_PART,
)


@dataclass
class FilterParameters:
    """Filtering parameters from the Run Config and the LabConfig."""

    stimulus_src_ip: str
    stimulus_dst_ip: str
    method: str
    expected_codes: str | list[str]
    setup_expected_codes: str | list[str] | None = None


def get_filter_parameters(
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
) -> FilterParameters:
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param filtering_options: list of MessageFilter
        (stimulus: HTTP POST / PUT ESRP -> PS, other: preliminary HTTP POST for PUT)
    :param lab_config: LabConfig instance
    :return: FilterParameters
    """
    messages_by_type = {m.message_type: m for m in filtering_options or []}
    stimulus = messages_by_type.get(FilterMessageType.STIMULUS)

    if not stimulus:
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "parameters for filtering"
        )

    method = (stimulus.http_request_method or "").strip().upper()
    if method not in ("POST", "PUT"):
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain supported "
            "http_request_method for the stimulus. Expected: POST or PUT, "
            f"Actual: '{stimulus.http_request_method}'"
        )

    expected_codes = stimulus.response_status_code
    if not expected_codes:
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "response_status_code value"
        )

    setup_expected_codes = None
    if method == "PUT":
        setup_post = messages_by_type.get(FilterMessageType.OTHER)
        setup_expected_codes = setup_post.response_status_code if setup_post else None
        if not setup_expected_codes:
            raise WrongConfigurationError(
                "It seems that the Run Config does not contain required "
                "response_status_code value for the preliminary HTTP POST"
            )
        if not isinstance(setup_expected_codes, list):
            setup_expected_codes = [setup_expected_codes]

    ip_by_interface_name = {}
    for entity in lab_config.entities:
        for interface in entity.interfaces:
            ip_by_interface_name[interface.name] = interface.ip

    stimulus_src_ip = ip_by_interface_name.get(stimulus.src_interface)
    stimulus_dst_ip = ip_by_interface_name.get(stimulus.dst_interface)

    if not stimulus_src_ip or not stimulus_dst_ip:
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    return FilterParameters(
        stimulus_src_ip=stimulus_src_ip,
        stimulus_dst_ip=stimulus_dst_ip,
        method=method,
        expected_codes=expected_codes,
        setup_expected_codes=setup_expected_codes,
    )


@dataclass
class TestData:
    """
    Holds all data gathered from the pcap that is needed to run
    the test checks.
    """

    method: Optional[str] = None
    expected_codes: str | list[str] | None = None
    setup_expected_codes: str | list[str] | None = None
    setup_post_message: Optional[Packet] = None
    setup_post_response: Optional[Packet] = None
    setup_post_response_code: Optional[str] = None
    stimulus_message: Optional[Packet] = None
    ps_response: Optional[Packet] = None
    ps_response_code: Optional[str] = None


def get_test_parameters(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
) -> TestData:
    filter_params = get_filter_parameters(lab_config, filtering_options)

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route(
        "esrp_ps", filter_params.stimulus_src_ip, filter_params.stimulus_dst_ip
    )

    data: dict = {
        "method": filter_params.method,
        "expected_codes": filter_params.expected_codes,
        "setup_expected_codes": filter_params.setup_expected_codes,
    }

    if filter_params.method == "PUT":
        # --- Step 1: preliminary HTTP POST creating the valid policy ------------------

        setup_post, setup_post_ts = fetcher.get_first_http_post(
            "esrp_ps", return_timestamp=True, url_contains=POLICIES_URL_PART
        )
        data["setup_post_message"] = setup_post

        if not setup_post:
            return TestData(**data)

        setup_post_response = fetcher.get_http_response_for("ps_esrp", setup_post)
        data["setup_post_response"] = setup_post_response

        if not setup_post_response:
            return TestData(**data)

        setup_post_response_msg = HttpMessage.from_packet(setup_post_response)
        setup_post_response_msg_code = (
            setup_post_response_msg.status_code if setup_post_response_msg else None
        )

        data["setup_post_response_code"] = (
            str(setup_post_response_msg_code)
            if setup_post_response_msg_code is not None
            else None
        )

        # --- Step 2: HTTP PUT with the updated policy (stimulus) ----------------------

        stimulus_message = fetcher.get_first_http_put(
            "esrp_ps", after_timestamp=setup_post_ts, url_contains=POLICIES_URL_PART
        )
    else:
        # --- Step 1: HTTP POST with the policy (stimulus) -----------------------------

        stimulus_message = fetcher.get_first_http_post(
            "esrp_ps", url_contains=POLICIES_URL_PART
        )

    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    # --- Policy Store response to the stimulus ----------------------------------------

    ps_response = fetcher.get_http_response_for("ps_esrp", stimulus_message)
    ps_response = None
    data["ps_response"] = ps_response

    if not ps_response:
        return TestData(**data)

    ps_response_msg = HttpMessage.from_packet(ps_response)
    ps_response_msg_code = ps_response_msg.status_code if ps_response_msg else None

    data["ps_response_code"] = (
        str(ps_response_msg_code) if ps_response_msg_code is not None else None
    )

    return TestData(**data)


def get_test_names() -> list:
    return ["Verify that Policy Store responded with expected response code"]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation: RunVariation,
):
    test_data = get_test_parameters(pcap_service, lab_config, filtering_options)

    is_put = test_data.method == "PUT"

    # Test system (ESRP) message missing -> NOT RUN;
    # Policy Store (IUT) response missing -> FAILED
    # Preliminary POST rejected by Policy Store -> NOT RUN

    has_setup_post = not is_put or test_data.setup_post_message is not None
    has_setup_post_response = not is_put or test_data.setup_post_response is not None
    is_setup_post_accepted = not is_put or (
        test_data.setup_post_response_code in test_data.setup_expected_codes
    )
    has_stimulus = is_setup_post_accepted and test_data.stimulus_message is not None
    has_response = has_stimulus and test_data.ps_response is not None

    def precondition_error(conditions: list[tuple[bool, str]]) -> str:
        """Error of the first unmet condition, in order."""
        return next((error for met, error in conditions if not met), "")

    response_conditions = [
        (has_setup_post, NOT_RUN_NO_SETUP_POST),
        (has_setup_post_response, FAILED_NO_SETUP_POST_RESPONSE),
        (
            is_setup_post_accepted,
            NOT_RUN_SETUP_POST_REJECTED.format(
                expected=" or ".join(test_data.setup_expected_codes or []),
                actual=test_data.setup_post_response_code,
            ),
        ),
        (has_stimulus, NOT_RUN),
        (has_response, NO_PS_RESPONSE),
    ]

    return [
        TestCheck(
            test_name="Verify that Policy Store responded with expected response code",
            test_method=validate_response_code,
            precondition=has_response,
            precondition_error=precondition_error(response_conditions),
            test_params={
                "expected_response_code": test_data.expected_codes,
                "response_code": test_data.ps_response_code,
            },
        )
    ]
