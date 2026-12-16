import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

from pyshark.packet.packet import Packet

from checks.general.checks import is_data_present
from services.aux_services.xml_services import (
    extract_all_xml_bodies_from_message,
    EasyXML,
)
from services.config.config_enum import FilterMessageType
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import RunVariation
from services.config.types.test_config import MessageFilter
from services.messages.packet_fetcher import PacketFetcher
from services.messages.sip.sip_message import SipMessage
from services.pcap_service import PcapCaptureService
from services.test_services.errors.var_not_found_error import VariationNotFoundError
from services.test_services.test_assessment_service import TestCheck
from tests.CHFE_024.checks import is_same_pos
from tests.CHFE_024.constants import (
    NO_STIMULUS_NOT_RUN,
    VARIATIONS,
    SIP_URI_SCHEMES,
    FAILED_NO_LOST_POST,
    FAILED_NO_LOST_XML,
    NOT_RUN_NO_ECRF_RESPONSE,
    FAILED_NO_REFER,
    SERVICE_URN_POLICE,
    SERVICE_URN_SOS,
    MANUAL_LOCATION_POS,
    LOCATION_POS_TOLERANCE,
)


def _normalize_endpoint(endpoint: Optional[str]) -> Optional[str]:
    """Returns the endpoint path without a trailing slash, or None."""
    return urlparse(endpoint or "").path.rstrip("/") or None


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
):
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param filtering_options: list of MessageFilter
    :param lab_config: LabConfig instance
    :return: Tuple of filtering parameters (stimulus_src_ip, stimulus_dst_ip,
        out_src_ip, out_dst_ip, lost_endpoint, body_contains)
    """
    messages_by_type = {m.message_type: m for m in filtering_options or []}
    stimulus = messages_by_type.get(FilterMessageType.STIMULUS)
    output = messages_by_type.get(FilterMessageType.OUTPUT)

    if not (stimulus and output):
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain required "
            "parameters for filtering"
        )

    ip_by_interface_name = {
        interface.name: interface.ip
        for entity in lab_config.entities
        for interface in entity.interfaces
    }

    stimulus_src_ip = ip_by_interface_name.get(stimulus.src_interface)
    stimulus_dst_ip = ip_by_interface_name.get(stimulus.dst_interface)
    out_src_ip = ip_by_interface_name.get(output.src_interface)
    out_dst_ip = ip_by_interface_name.get(output.dst_interface)

    required_ips = (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
    )
    if None in required_ips:
        raise WrongConfigurationError(
            "It seems that the LabConfig does not contain required parameters for IP addresses"
        )

    lost_endpoint = _normalize_endpoint(output.header_contains)
    body_contains = output.body_contains

    if not (body_contains and lost_endpoint):
        raise WrongConfigurationError(
            "It seems that the Run Config does not contain body_contains or header_contains values"
        )

    return (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
        lost_endpoint,
        body_contains,
    )


def _get_variation_number(variation: RunVariation) -> int:
    variation_number = VARIATIONS.get(variation.name)
    if variation_number is None:
        raise VariationNotFoundError(
            f"Unknown variation name: '{variation.name}'\n"
            f"Expected variation names by Test Case: '{VARIATIONS}'"
        )
    return variation_number


def _parse_pos(value) -> Optional[list[float]]:
    """
    Parse coordinates into a list of floats.
    Accepts:
    - a list/tuple of numbers or numeric strings, e.g. [40.71, -73.99] or ['40.71', '-73.99'];
    - a str with values separated by whitespace and/or commas,
      e.g. '40.71 -73.99' (GML 'pos'), '40.71,-73.99', '40.71, -73.99'.
    :param value: coordinates in any of the forms above
    :return: [lat, lon, ...] as floats, or None if value has less than 2 numeric coordinates
        or is of another type
    """
    if isinstance(value, (list, tuple)):
        parts = value
    elif isinstance(value, str):
        parts = [part for part in re.split(r"[\s,]+", value.strip()) if part]
    else:
        return None
    try:
        coords = [float(part) for part in parts]
    except (TypeError, ValueError):
        return None
    return coords if len(coords) >= 2 else None


@dataclass
class TestData:
    """
    Holds all data gathered from the pcap that is needed to run
    the test checks.
    """

    stimulus_message: Optional[Packet] = None
    stimulus_location_pos: Optional[list[float]] = None
    chfe_ecrf_post_message: Optional[Packet] = None
    lost_has_find_service: bool = False
    lost_service: Optional[str] = None
    lost_location_pos: Optional[list[float]] = None
    ecrf_response_message: Optional[Packet] = None
    ecrf_sip_uris: Optional[list[str]] = None
    chfe_esrp_refer_message: Optional[Packet] = None
    refer_to: Optional[str] = None
    refer_to_target_uri: Optional[str] = None
    chfe_ecrf_post_body: Optional[str] = None
    lost_location_xml: Optional[str] = None


def get_test_parameters(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
):
    (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
        lost_endpoint,
        body_contains,
    ) = get_filter_parameters(lab_config, filtering_options)

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("esrp_chfe", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("chfe_ecrf-lvf", out_src_ip, out_dst_ip)

    data: dict = {}

    # --- Step 1: initial call SIP INVITE ESRP -> CHFE (stimulus) ------------------

    stimulus_message, stimulus_ts = fetcher.get_first_sip_invite(
        "esrp_chfe", return_timestamp=True
    )
    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    stimulus_call_id = SipMessage.from_packet(stimulus_message).call_id

    stimulus_xml_content = extract_all_xml_bodies_from_message(stimulus_message)
    stimulus_location_xml = stimulus_xml_content[0] if stimulus_xml_content else None
    stimulus_pidf_xml = (
        EasyXML(stimulus_location_xml) if stimulus_location_xml else None
    )

    data["stimulus_location_pos"] = _parse_pos(
        getattr(
            stimulus_pidf_xml, "tuple_status_geopriv_location-info_point_pos_text", None
        )
    )

    # --- Step 2: CHFE sends HTTP POST with LoST <findService> to ECRF-LVF --------

    chfe_ecrf_post_message, chfe_ecrf_post_ts = fetcher.get_first_http_post(
        "chfe_ecrf-lvf",
        return_timestamp=True,
        after_timestamp=stimulus_ts,
        url_contains=lost_endpoint,
        body_part=body_contains,
    )
    data["chfe_ecrf_post_message"] = chfe_ecrf_post_message

    if not chfe_ecrf_post_message:
        return TestData(**data)

    chfe_ecrf_post_xml_content = extract_all_xml_bodies_from_message(
        chfe_ecrf_post_message
    )
    chfe_ecrf_post_body = (
        chfe_ecrf_post_xml_content[0] if chfe_ecrf_post_xml_content else None
    )
    chfe_ecrf_post_xml = EasyXML(chfe_ecrf_post_body) if chfe_ecrf_post_body else None
    data["chfe_ecrf_post_body"] = chfe_ecrf_post_body
    data["lost_location_xml"] = (
        getattr(chfe_ecrf_post_xml, "location_node", None) or None
    )

    data["lost_has_find_service"] = bool(
        getattr(chfe_ecrf_post_xml, "findService", False)
    )
    data["lost_service"] = getattr(chfe_ecrf_post_xml, "service_text", None) or None
    data["lost_location_pos"] = _parse_pos(
        getattr(chfe_ecrf_post_xml, "location_point_pos_text", None)
    )

    # --- Step 3: HTTP response from Test System ECRF-LVF to that POST -------------

    ecrf_response_message, ecrf_response_ts = fetcher.get_http_response_for(
        "ecrf-lvf_chfe", chfe_ecrf_post_message, return_timestamp=True
    )
    data["ecrf_response_message"] = ecrf_response_message

    if not ecrf_response_message:
        return TestData(**data)

    ecrf_response_xml_content = extract_all_xml_bodies_from_message(
        ecrf_response_message
    )

    ecrf_response_body = (
        ecrf_response_xml_content[0] if ecrf_response_xml_content else None
    )
    ecrf_response_xml = EasyXML(ecrf_response_body) if ecrf_response_body else None
    data["ecrf_sip_uris"] = [
        uri
        for uri in getattr(ecrf_response_xml, "mapping_uri_text_list", [])
        if isinstance(uri, str) and uri.lower().startswith(SIP_URI_SCHEMES)
    ]

    # --- Step 4: CHFE sends SIP REFER to Test System ESRP -------------------------

    chfe_esrp_refer_message = fetcher.get_first_sip_refer(
        "chfe_esrp",
        after_timestamp=ecrf_response_ts,
        call_id=stimulus_call_id,
    )
    data["chfe_esrp_refer_message"] = chfe_esrp_refer_message

    if not chfe_esrp_refer_message:
        return TestData(**data)

    refer_msg = SipMessage.from_packet(chfe_esrp_refer_message)
    refer_to_header = refer_msg.refer_to[0] if refer_msg.refer_to else None
    data["refer_to"] = refer_to_header.raw if refer_to_header else None

    data["refer_to_target_uri"] = (
        refer_to_header.uri.partition("?")[0]
        if refer_to_header and refer_to_header.uri
        else None
    )

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Verify CHFE sends HTTP POST with LoST <findService> request to ECRF-LVF",
        "Verify LoST <service> element value is 'urn:emergency:service:responder.police'",
        "Verify LoST <service> element value is 'urn:service:sos'",
        "Verify LoST <location> element matches the location from PIDF-LO of the initial SIP INVITE",
        "Verify LoST <location> element matches the location entered manually on CHFE",
        "Verify CHFE sends SIP REFER to ESRP with 'Refer-To' header field containing SIP URI from <uri> of ECRF-LVF response",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    run_variation: RunVariation,
) -> list:
    variation_number = _get_variation_number(run_variation)
    test_data = get_test_parameters(pcap_service, lab_config, filtering_options)

    # --- Precondition flags ---------------------------------------------------------

    # Test system (ESRP, ECRF-LVF) messages: missing -> NOT RUN
    # CHFE (IUT) messages: missing -> FAILED

    has_stimulus = test_data.stimulus_message is not None
    has_lost_post = has_stimulus and test_data.chfe_ecrf_post_message is not None
    has_lost_xml = has_lost_post and bool(test_data.chfe_ecrf_post_body)
    has_ecrf_response = has_lost_post and test_data.ecrf_response_message is not None
    has_refer = has_ecrf_response and test_data.chfe_esrp_refer_message is not None

    lost_service = test_data.lost_service
    lost_location_pos = test_data.lost_location_pos
    ecrf_sip_uris = test_data.ecrf_sip_uris or []

    def precondition_error(conditions: list[tuple[bool, str]]) -> str:
        """Error of the first unmet condition, in order."""
        return next((error for met, error in conditions if not met), "")

    lost_conditions = [
        (has_stimulus, NO_STIMULUS_NOT_RUN),
        (has_lost_post, FAILED_NO_LOST_POST),
        (has_lost_xml, FAILED_NO_LOST_XML),
    ]
    refer_conditions = [
        (has_stimulus, NO_STIMULUS_NOT_RUN),
        (has_lost_post, FAILED_NO_LOST_POST),
        (has_ecrf_response, NOT_RUN_NO_ECRF_RESPONSE),
        (has_refer, FAILED_NO_REFER),
    ]

    lost_fields = {
        "precondition": has_lost_xml,
        "precondition_error": precondition_error(lost_conditions),
    }
    refer_fields = {
        "precondition": has_refer,
        "precondition_error": precondition_error(refer_conditions),
    }

    # --- LoST <findService> -------------------------------------------------------

    check_list = [
        TestCheck(
            test_name="Verify CHFE sends HTTP POST with LoST <findService> request to ECRF-LVF",
            test_method=is_data_present,
            **lost_fields,
            test_params={
                "test_data": test_data.lost_has_find_service,
                "error": (
                    "FAILED -> No LoST <findService> request found in HTTP POST from CHFE to ECRF-LVF. "
                    f"Actual body: {test_data.chfe_ecrf_post_body!r}"
                ),
            },
        ),
    ]

    # --- Variation-specific <service> and <location> ------------------------------

    if variation_number == 1:
        check_list.extend(
            [
                TestCheck(
                    test_name="Verify LoST <service> element value is 'urn:emergency:service:responder.police'",
                    test_method=is_data_present,
                    **lost_fields,
                    test_params={
                        "test_data": lost_service == SERVICE_URN_POLICE,
                        "error": (
                            f"FAILED -> LoST <service> element value is not '{SERVICE_URN_POLICE}'. "
                            f"Actual: {lost_service!r}"
                        ),
                    },
                ),
                TestCheck(
                    test_name="Verify LoST <location> element matches the location from PIDF-LO of the initial SIP INVITE",
                    test_method=is_data_present,
                    **lost_fields,
                    test_params={
                        "test_data": is_same_pos(
                            lost_location_pos, test_data.stimulus_location_pos
                        ),
                        "error": (
                            "FAILED -> LoST <location> does not match PIDF-LO of the initial SIP INVITE "
                            f"(tolerance {LOCATION_POS_TOLERANCE} deg). "
                            f"Expected Point pos: {test_data.stimulus_location_pos}, "
                            f"actual XML of <location> node: {test_data.lost_location_xml!r}"
                        ),
                    },
                ),
            ]
        )
    elif variation_number == 2:
        check_list.extend(
            [
                TestCheck(
                    test_name="Verify LoST <service> element value is 'urn:service:sos'",
                    test_method=is_data_present,
                    **lost_fields,
                    test_params={
                        "test_data": lost_service == SERVICE_URN_SOS,
                        "error": (
                            f"FAILED -> LoST <service> element value is not '{SERVICE_URN_SOS}'. "
                            f"Actual: {lost_service!r}"
                        ),
                    },
                ),
                TestCheck(
                    test_name="Verify LoST <location> element matches the location entered manually on CHFE",
                    test_method=is_data_present,
                    **lost_fields,
                    test_params={
                        "test_data": is_same_pos(
                            lost_location_pos, MANUAL_LOCATION_POS
                        ),
                        "error": (
                            "FAILED -> LoST <location> does not match the location entered manually on CHFE "
                            f"(tolerance {LOCATION_POS_TOLERANCE} deg). "
                            f"Expected Point pos: {MANUAL_LOCATION_POS}, "
                            f"actual XML of <location> node: {test_data.lost_location_xml!r}"
                        ),
                    },
                ),
            ]
        )

    # --- SIP REFER to ESRP with URI from ECRF-LVF -----------------------------------

    check_list.append(
        TestCheck(
            test_name="Verify CHFE sends SIP REFER to ESRP with 'Refer-To' header field containing SIP URI from <uri> of ECRF-LVF response",
            test_method=is_data_present,
            **refer_fields,
            test_params={
                "test_data": test_data.refer_to_target_uri in ecrf_sip_uris,
                "error": (
                    "FAILED -> 'Refer-To' header field of SIP REFER does not contain SIP URI "
                    f"from <uri> of ECRF-LVF response. Expected one of: {ecrf_sip_uris}, "
                    f"actual 'Refer-To': {test_data.refer_to!r}"
                ),
            },
        )
    )

    return check_list
