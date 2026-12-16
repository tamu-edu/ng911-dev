from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

from pyshark.packet.packet import Packet

from checks.general.checks import is_test_data_the_same
from checks.http.checks import validate_response_code_class
from services.aux_services.aux_services import get_http_response_code, get_x5u
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import RunVariation, MessageFilter
from services.messages.http.http_message import HttpMessage
from services.messages.packet_fetcher import PacketFetcher
from services.pcap_service import PcapCaptureService
from services.test_services.errors.var_not_found_error import VariationNotFoundError
from services.test_services.test_assessment_service import TestCheck
from tests.PS_018.constants import (
    NOT_RUN,
    NO_PS_RESPONSE,
    NO_X5U,
    VARIATIONS,
    REFERENCE_VARIATIONS,
    SUCCESS_VARIATIONS,
)


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
):
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param filtering_options: list of MessageFilter
    :param lab_config: LabConfig instance
    :return: Tuple of filtering parameters (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip,
                                            expected_response_code, url_part), strings.
                                            out_* IPs (PS -> LIS dereferencing GET) can be None
    """
    stimulus = None
    output = None
    stimulus_src_ip = None
    stimulus_dst_ip = None
    out_src_ip = None
    out_dst_ip = None
    expected_response_code = None
    url_part = None

    for message in filtering_options:
        if (
            message.message_type == FilterMessageType.STIMULUS
            and message.http_request_method == "POST"
        ):
            stimulus = message
            expected_response_code = message.response_status_code
            url_part = message.header_contains
        elif message.http_request_method == "GET":
            output = message

    if stimulus:
        for entity in lab_config.entities:
            for interface in entity.interfaces:
                if interface.name == stimulus.src_interface:
                    stimulus_src_ip = interface.ip
                elif interface.name == stimulus.dst_interface:
                    stimulus_dst_ip = interface.ip
                if output:
                    if interface.name == output.src_interface:
                        out_src_ip = interface.ip
                    elif interface.name == output.dst_interface:
                        out_dst_ip = interface.ip
        if (
            stimulus_src_ip is None
            or stimulus_dst_ip is None
            or not expected_response_code
            or not url_part
        ):
            raise WrongConfigurationError(
                "It seems that the LabConfig or Run Config does not contain required "
                "parameters for IP addresses, response_status_code or header_contains"
            )
        return (
            stimulus_src_ip,
            stimulus_dst_ip,
            out_src_ip,
            out_dst_ip,
            expected_response_code,
            url_part,
        )
    else:
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "parameters for filtering"
        )


def _get_variation_number(variation: RunVariation) -> int:
    variation_number = VARIATIONS.get(variation.name)
    if variation_number is None:
        raise VariationNotFoundError(
            f"Unknown variation name: '{variation.name}'\n"
            f"Expected variation names by Test Case: '{VARIATIONS}'"
        )
    return variation_number


@dataclass
class TestData:
    """
    Holds all data gathered from the pcap that is needed to run
    the test checks.
    """

    stimulus_message: Optional[Packet] = None
    ps_response: Optional[Packet] = None
    ps_response_code: Optional[str] = None
    expected_code: Optional[str] = None
    x5u: Optional[str] = None
    x5u_request_uri: Optional[str] = None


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
        expected_code,
        url_part,
    ) = get_filter_parameters(lab_config, filtering_options)

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("esrp_ps", stimulus_src_ip, stimulus_dst_ip)
    if variation_number in REFERENCE_VARIATIONS:
        if not (out_src_ip and out_dst_ip):
            raise WrongConfigurationError(
                "It seems that the Run Config does not contain HTTP GET filter "
                "(PS -> LIS) required for 'x5u' dereferencing check"
            )
        fetcher.add_route("ps_lis", out_src_ip, out_dst_ip)

    data: dict = {"expected_code": expected_code}

    stimulus_message, stimulus_ts = fetcher.get_first_http_post(
        "esrp_ps", return_timestamp=True, url_contains=url_part
    )
    data["stimulus_message"] = stimulus_message
    if not stimulus_message:
        return TestData(**data)

    # Policy Store response to the stimulus request
    ps_response = fetcher.get_http_response_for("ps_esrp", stimulus_message)
    data["ps_response"] = ps_response
    data["ps_response_code"] = get_http_response_code(ps_response)

    if variation_number in REFERENCE_VARIATIONS:
        # Policy Store dereferencing request to the "x5u" URL
        x5u = get_x5u(stimulus_message)
        data["x5u"] = x5u
        if x5u:
            x5u_request = fetcher.get_first_http_get(
                "ps_lis",
                after_timestamp=stimulus_ts,
                url_contains=urlparse(x5u).path,
            )
            x5u_request_msg = (
                HttpMessage.from_packet(x5u_request) if x5u_request else None
            )
            data["x5u_request_uri"] = (
                x5u_request_msg.request_target if x5u_request_msg else None
            )

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Verify that Policy Store responded with 201 code",
        "Verify that Policy Store responded with 4xx code",
        "Verify that Policy Store sent HTTP GET to the URL from 'x5u' header",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation: RunVariation,
):
    variation_number = _get_variation_number(variation)
    test_data = get_test_parameters(
        pcap_service, lab_config, filtering_options, variation_number
    )

    has_stimulus = bool(test_data.stimulus_message)
    has_response = has_stimulus and bool(test_data.ps_response)

    if variation_number in SUCCESS_VARIATIONS:
        test_checks = [
            TestCheck(
                test_name="Verify that Policy Store responded with 201 code",
                test_method=is_test_data_the_same,
                precondition=has_response,
                precondition_error=NO_PS_RESPONSE if has_stimulus else NOT_RUN,
                test_params={
                    "expected_data": test_data.expected_code,
                    "actual_data": test_data.ps_response_code,
                },
            )
        ]
    else:
        test_checks = [
            TestCheck(
                test_name="Verify that Policy Store responded with 4xx code",
                test_method=validate_response_code_class,
                precondition=has_response,
                precondition_error=NO_PS_RESPONSE if has_stimulus else NOT_RUN,
                test_params={
                    "expected_response_code_class": test_data.expected_code,
                    "response_code": test_data.ps_response_code,
                },
            )
        ]

    if variation_number in REFERENCE_VARIATIONS:
        test_checks.append(
            TestCheck(
                test_name="Verify that Policy Store sent HTTP GET to the URL from 'x5u' header",
                test_method=is_test_data_the_same,
                precondition=has_stimulus and bool(test_data.x5u),
                precondition_error=NOT_RUN if not has_stimulus else NO_X5U,
                test_params={
                    "expected_data": test_data.x5u,
                    "actual_data": test_data.x5u_request_uri,
                    "error": "HTTP GET request to the 'x5u' URL not found or URL doesn't match",
                },
            )
        )

    return test_checks
