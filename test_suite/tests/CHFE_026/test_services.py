from dataclasses import dataclass

from pyshark.packet.packet import Packet

from checks.general.checks import (
    is_data_present,
    is_test_data_the_same,
)
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import MessageFilter, RunVariation
from services.messages.packet_fetcher import PacketFetcher
from services.messages.sip.sip_message import SipMessage
from services.pcap_service import PcapCaptureService
from services.test_services.errors.var_not_found_error import VariationNotFoundError
from services.test_services.test_assessment_service import TestCheck
from tests.CHFE_019.checks import validate_single_refer_to
from tests.CHFE_026.checks import (
    validate_refer_to_entity_number,
    validate_refer_to_psap_uri,
)
from tests.CHFE_026.constants import (
    BRIDGE_INTERFACE,
    CHFE_BRIDGE_INTERFACE,
    EXPECTED_ENTITY_NUMBER,
    EXPECTED_PSAP_URI,
    NOT_RUN,
    VARIATION_ENTITY,
    VARIATION_PSAP,
    VARIATIONS,
)


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
) -> tuple[str, str, str, str, str, str]:
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param lab_config: LabConfig instance
    :param filtering_options: list of MessageFilter
    :return: Tuple (stimulus_src_ip, stimulus_dst_ip, out_src_ip, out_dst_ip,
        chfe_bridge_ip, bridge_chfe_ip)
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

    filter_ips = (
        ip_by_interface_name.get(stimulus.src_interface),
        ip_by_interface_name.get(stimulus.dst_interface),
        ip_by_interface_name.get(output.src_interface),
        ip_by_interface_name.get(output.dst_interface),
        ip_by_interface_name.get(CHFE_BRIDGE_INTERFACE),
        ip_by_interface_name.get(BRIDGE_INTERFACE),
    )

    if None in filter_ips:
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    return filter_ips


@dataclass
class TestData:
    """
    Holds data gathered from the PCAP required for CHFE_026 checks.
    """

    stimulus_message: Packet | None = None
    bcf_contact_uri: str | None = None

    # CHFE -> BRIDGE (must not be sent)
    chfe_bridge_invite_message: Packet | None = None
    chfe_bridge_refer_message: Packet | None = None

    # CHFE -> ESRP REFER
    refer_message: Packet | None = None
    refer_request_uri: str | None = None
    refer_to_count: int = 0
    refer_to_uri: str | None = None


def get_test_parameters(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
) -> TestData:
    (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
        chfe_bridge_ip,
        bridge_chfe_ip,
    ) = get_filter_parameters(lab_config, filtering_options)

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("esrp_chfe", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("chfe_esrp", out_src_ip, out_dst_ip)
    fetcher.add_route("chfe_bridge", chfe_bridge_ip, bridge_chfe_ip)

    data = {}

    # ESRP to CHFE stimulus INVITE
    stimulus_message, stimulus_ts = fetcher.get_first_sip_invite(
        "esrp_chfe", return_timestamp=True
    )
    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    stimulus_sip = SipMessage.from_packet(stimulus_message)
    data["bcf_contact_uri"] = (
        stimulus_sip.contact[0].uri if stimulus_sip.contact else None
    )

    # CHFE must not seize the bridge
    data["chfe_bridge_invite_message"] = fetcher.get_first_sip_invite(
        "chfe_bridge", after_timestamp=stimulus_ts
    )
    data["chfe_bridge_refer_message"] = fetcher.get_first_sip_refer(
        "chfe_bridge", after_timestamp=stimulus_ts
    )

    # CHFE to ESRP REFER within the call dialog
    refer_message = fetcher.get_first_sip_refer(
        "chfe_esrp",
        after_timestamp=stimulus_ts,
        call_id=stimulus_sip.call_id,
    )
    data["refer_message"] = refer_message

    if not refer_message:
        return TestData(**data)

    refer_sip = SipMessage.from_packet(refer_message)
    data["refer_request_uri"] = refer_sip.request_line.uri
    data["refer_to_count"] = len(refer_sip.refer_to or [])
    data["refer_to_uri"] = refer_sip.refer_to[0].uri if refer_sip.refer_to else None

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Verify that CHFE did not send SIP INVITE to BRIDGE before or during the blind transfer",
        "Verify that CHFE did not send SIP REFER to BRIDGE before or during the blind transfer",
        "Verify that CHFE sends SIP REFER towards Test System BCF",
        "Verify that SIP REFER Request-URI matches the Contact of Test System BCF from the initial INVITE",
        "Verify that SIP REFER contains exactly one Refer-To header field",
        "Verify that Refer-To contains the transfer-to PSAP (CHFE2) SIP/SIPS URI",
        "Verify that Refer-To contains the telephone number of the other entity",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    run_variation: RunVariation,
) -> list:
    if run_variation.name not in VARIATIONS:
        raise VariationNotFoundError(
            f"Unknown variation name: '{run_variation.name}'\n"
            f"Expected variation names by Test Case: {', '.join(VARIATIONS)}"
        )

    test_data = get_test_parameters(pcap_service, lab_config, filtering_options)

    check_list = [
        TestCheck(
            test_name="Verify that CHFE did not send SIP INVITE to BRIDGE before or during the blind transfer",
            precondition=bool(test_data.stimulus_message),
            precondition_error=NOT_RUN,
            test_method=is_data_present,
            test_params={
                "test_data": not test_data.chfe_bridge_invite_message,
                "error": "FAILED -> CHFE should not send SIP INVITE to BRIDGE before or during the blind transfer",
            },
        ),
        TestCheck(
            test_name="Verify that CHFE did not send SIP REFER to BRIDGE before or during the blind transfer",
            precondition=bool(test_data.stimulus_message),
            precondition_error=NOT_RUN,
            test_method=is_data_present,
            test_params={
                "test_data": not test_data.chfe_bridge_refer_message,
                "error": "FAILED -> CHFE should not send SIP REFER to BRIDGE before or during the blind transfer",
            },
        ),
        TestCheck(
            test_name="Verify that CHFE sends SIP REFER towards Test System BCF",
            test_method=is_data_present,
            precondition=bool(test_data.stimulus_message),
            precondition_error=NOT_RUN,
            test_params={
                "test_data": test_data.refer_message,
                "error": "FAILED -> SIP REFER message from CHFE to ESRP not found",
            },
        ),
        TestCheck(
            test_name="Verify that SIP REFER Request-URI matches the Contact of Test System BCF from the initial INVITE",
            test_method=is_test_data_the_same,
            precondition=bool(test_data.stimulus_message),
            precondition_error=NOT_RUN,
            test_params={
                "expected_data": test_data.bcf_contact_uri,
                "actual_data": test_data.refer_request_uri,
            },
        ),
        TestCheck(
            test_name="Verify that SIP REFER contains exactly one Refer-To header field",
            test_method=validate_single_refer_to,
            precondition=bool(test_data.stimulus_message),
            precondition_error=NOT_RUN,
            test_params={
                "refer_message": test_data.refer_message,
                "refer_to_count": test_data.refer_to_count,
            },
        ),
    ]

    if run_variation.name == VARIATION_PSAP:
        check_list.append(
            TestCheck(
                test_name="Verify that Refer-To contains the transfer-to PSAP (CHFE2) SIP/SIPS URI",
                test_method=validate_refer_to_psap_uri,
                precondition=bool(test_data.stimulus_message),
                precondition_error=NOT_RUN,
                test_params={
                    "refer_message": test_data.refer_message,
                    "refer_to_uri": test_data.refer_to_uri,
                    "expected_uri": EXPECTED_PSAP_URI,
                },
            )
        )
    elif run_variation.name == VARIATION_ENTITY:
        check_list.append(
            TestCheck(
                test_name="Verify that Refer-To contains the telephone number of the other entity",
                test_method=validate_refer_to_entity_number,
                precondition=bool(test_data.stimulus_message),
                precondition_error=NOT_RUN,
                test_params={
                    "refer_message": test_data.refer_message,
                    "refer_to_uri": test_data.refer_to_uri,
                    "expected_number": EXPECTED_ENTITY_NUMBER,
                },
            )
        )

    return check_list
