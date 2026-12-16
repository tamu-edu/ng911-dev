from dataclasses import dataclass
from urllib.parse import urlsplit

from pyshark.packet.packet import Packet

from checks.general.checks import is_data_present
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import MessageFilter, RunVariation
from services.messages.http.http_message import HttpMessage
from services.messages.packet_fetcher import PacketFetcher
from services.messages.sip.sip_message import SipMessage
from services.pcap_service import PcapCaptureService
from services.test_services.test_assessment_service import TestCheck
from tests.CHFE_025.checks import (
    describe_missing_eido_range,
    describe_missing_get,
    get_eido_accept_ranges,
    validate_eido_accept_version,
)
from tests.CHFE_025.constants import (
    NOT_RUN_NO_EIDO_URI,
    EIDO_PURPOSE,
)


def _target_path(request_target: str | None) -> str | None:
    """Strip scheme/host from an absolute-form request target, keep path + query."""
    if not request_target:
        return None
    parts = urlsplit(request_target)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


@dataclass
class TestData:
    """
    Holds all data gathered from the pcap that is needed to run
    the test checks.
    """

    stimulus_message: Packet | None = None
    eido_uri: str | None = None
    eido_get_request: Packet | None = None
    accept_headers: list[str] | None = None
    observed_get_uris: list[str] | None = None


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
):
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param lab_config: LabConfig instance
    :param filtering_options: list of MessageFilter
    :return: Tuple of filtering parameters (stimulus_src_ip, stimulus_dst_ip,
        out_src_ip, out_dst_ip), strings
    """
    messages_by_type = {m.message_type: m for m in filtering_options or []}
    stimulus = messages_by_type.get(FilterMessageType.STIMULUS)
    output = messages_by_type.get(FilterMessageType.OUTPUT)

    if not (stimulus and output):
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "parameters for filtering"
        )

    ip_by_interface_name = {}
    for entity in lab_config.entities:
        for interface in entity.interfaces:
            ip_by_interface_name[interface.name] = interface.ip

    stimulus_src_ip = ip_by_interface_name.get(stimulus.src_interface)
    stimulus_dst_ip = ip_by_interface_name.get(stimulus.dst_interface)
    out_src_ip = ip_by_interface_name.get(output.src_interface)
    out_dst_ip = ip_by_interface_name.get(output.dst_interface)

    if None in (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip):
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    return stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip


def get_test_parameters(
    pcap_service: PcapCaptureService,
    filtering_data: tuple,
):
    stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip = filtering_data

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("bridge_chfe", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("chfe_ps", out_src_ip, out_dst_ip)

    data: dict = {}

    # Get BRIDGE to CHFE stimulus message
    stimulus_message, stimulus_ts = fetcher.get_first_sip_invite(
        "bridge_chfe", return_timestamp=True
    )
    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    # Get EIDO URI from the Call-Info header of the SIP INVITE
    call_infos = SipMessage.from_packet(stimulus_message).call_info or []
    data["eido_uri"] = next(
        (info.uri for info in call_infos if info.purpose == EIDO_PURPOSE), None
    )

    if not data["eido_uri"]:
        return TestData(**data)

    # All GET requests CHFE -> Policy Store after the INVITE
    get_packets = fetcher.get_http_gets("chfe_ps", after_timestamp=stimulus_ts)
    data["observed_get_uris"] = [
        HttpMessage.from_packet(packet).request_target for packet in get_packets
    ]

    # Get CHFE to Policy Store HTTP GET request to the EIDO URI.
    # Match the full path (+ query) exactly: a substring match gave false
    # positives for empty/partial paths and for longer paths sharing a prefix.
    expected = urlsplit(data["eido_uri"])
    expected_target = (expected.path or "/") + (
        f"?{expected.query}" if expected.query else ""
    )
    eido_get_request = next(
        (
            packet
            for packet, target in zip(get_packets, data["observed_get_uris"])
            if _target_path(target) == expected_target
        ),
        None,
    )
    data["eido_get_request"] = eido_get_request

    if eido_get_request:
        data["accept_headers"] = HttpMessage.from_packet(eido_get_request).headers.get(
            "accept"
        )

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Validate if CHFE sent HTTP GET request to the EIDO URI from Call-Info",
        "Validate if HTTP GET request contains 'Accept' header with 'application/emergency.eido+json' media range",
        "Validate if 'version' parameter of the EIDO media range is a comma-separated list of integer major versions",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    run_variation: RunVariation,
) -> list:

    filtering_data = get_filter_parameters(lab_config, filtering_options)
    test_data = get_test_parameters(pcap_service, filtering_data)

    eido_ranges = get_eido_accept_ranges(test_data.accept_headers)

    return [
        TestCheck(
            test_name="Validate if CHFE sent HTTP GET request to the EIDO URI from Call-Info",
            test_method=is_data_present,
            precondition=bool(test_data.eido_uri),
            precondition_error=NOT_RUN_NO_EIDO_URI,
            test_params={
                "test_data": test_data.eido_get_request,
                "error": describe_missing_get(
                    test_data.eido_uri, test_data.observed_get_uris or []
                ),
            },
        ),
        TestCheck(
            test_name="Validate if HTTP GET request contains 'Accept' header with 'application/emergency.eido+json' media range",
            test_method=is_data_present,
            precondition=bool(test_data.eido_uri),
            precondition_error=NOT_RUN_NO_EIDO_URI,
            test_params={
                "test_data": eido_ranges,
                "error": describe_missing_eido_range(test_data.accept_headers),
            },
        ),
        TestCheck(
            test_name="Validate if 'version' parameter of the EIDO media range is a comma-separated list of integer major versions",
            test_method=validate_eido_accept_version,
            # TestCheck only skips on False/None, so pass a bool, not the list
            precondition=bool(test_data.eido_uri),
            precondition_error=NOT_RUN_NO_EIDO_URI,
            test_params={"eido_ranges": eido_ranges},
        ),
    ]
