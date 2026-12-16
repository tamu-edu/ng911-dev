import re
from dataclasses import dataclass, asdict, field
from typing import Any, Optional

from checks.sip.call_info_header_field_checks.checks import (
    test_incident_tracking_id_urn,
    test_incident_tracking_id_string_id,
    test_incident_tracking_id_fqdn,
    test_emergency_call_id_urn,
    test_emergency_call_id_string_id,
    test_emergency_call_id_fqdn,
)
from checks.sip.header_field_checks.checks import (
    test_adding_header_field_on_top_of_its_section,
    test_urn_service_sos_in_request_uri,
    test_urn_service_sos_in_to_header_field,
    test_all_header_fields_are_same,
    test_header_unchanged_if_equals,
    test_resource_priority_unchanged_if_valid,
    test_from_unchanged_if_valid_verstat,
)
from checks.general.checks import (
    test_if_parameter_has_expected_value,
    test_if_parameter_has_one_of_expected_values,
    is_data_present,
    is_test_data_the_same,
)

from services.aux_services.message_services import (
    get_header_field_value,
    extract_all_contents_from_message_body,
    extract_json_data_from_http,
)
from services.aux_services.sip_msg_body_services import clean_up_string

from services.aux_services.sip_services import (
    extract_sip_header_values,
    get_list_of_all_header_fields_from_sip_message,
)
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import MessageFilter, RunVariation
from services.message_collector_service import MessageCollectorService
from services.pcap_service import PcapCaptureService
from enums import PacketTypeEnum
from services.test_services.test_assessment_service import TestCheck
from tests.BCF_004.checks import validate_bcf_and_source_id
from checks.http.checks import validate_response_code_class
from checks.http.lost_checks.checks import test_http_lost_find_service_response
from tests.INTEROP_001.checks import (
    test_policy_array_elements_are_valid,
    test_geolocation_is_valid,
    validate_contact_header_field,
    validate_sdp_media_message_body,
    validate_chfe_contains_osp_geolocation,
    validate_device_fqdn_in_policy_request,
    validate_held_location_request_xml,
    validate_held_location_response_xml,
    validate_policy_queue_name_requested,
    validate_route_action_in_policy_response,
    validate_non_sdp_bodies_preserved,
    validate_xml_body,
)
from tests.INTEROP_001.constants import (
    CHFE_POLICY_QUEUE_NAME,
    ESRP_POLICY_QUEUE_NAME,
    HEADERS_EXCEPTION_LIST,
)


@dataclass
class InviteData:
    """All extracted fields from a single SIP INVITE."""

    message: Optional[object] = None
    message_descr: Optional[str] = None
    all_headers: Optional[list] = None
    message_body: Optional[list] = None
    call_info_header: Optional[str] = None
    call_id: Optional[str] = None
    incident_id: Optional[str] = None
    emergency_source: Optional[str] = None
    resource_priority: Optional[str] = None
    geolocation: Optional[object] = None
    request_uri: Optional[str] = None
    to_header: Optional[str] = None
    from_header: Optional[str] = None
    contact_header: Optional[str] = None
    route_header: Optional[str] = None
    via_header: Optional[str] = None
    record_route_header: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def _extract_invite_data(message, message_descr) -> InviteData:
    return InviteData(
        message=message,
        message_descr=message_descr,
        all_headers=get_list_of_all_header_fields_from_sip_message(message),
        message_body=extract_all_contents_from_message_body(message),
        call_info_header=clean_up_string(get_header_field_value(message, "Call-Info")),
        call_id=clean_up_string(
            str(
                extract_sip_header_values(
                    message, "Call-Info", "purpose=emergency-CallId"
                )
            )
        ),
        incident_id=clean_up_string(
            str(
                extract_sip_header_values(
                    message, "Call-Info", "purpose=emergency-IncidentId"
                )
            )
        ),
        resource_priority=clean_up_string(
            get_header_field_value(message, "Resource-Priority")
        ),
        emergency_source=extract_sip_header_values(
            message, "Call-Info", "purpose=emergency-source"
        ),
        geolocation=get_header_field_value(message, "Geolocation"),
        request_uri=(
            message.sip.get("r_uri")
            if message and hasattr(message.sip, "r_uri")
            else None
        ),
        to_header=clean_up_string(get_header_field_value(message, "To")),
        from_header=clean_up_string(get_header_field_value(message, "From")),
        contact_header=clean_up_string(get_header_field_value(message, "Contact")),
        route_header=clean_up_string(get_header_field_value(message, "Route")),
        via_header=clean_up_string(get_header_field_value(message, "Via")),
        record_route_header=clean_up_string(
            get_header_field_value(message, "Record-Route")
        ),
    )


@dataclass
class MessageData:
    """All extracted fields from a single SIP INVITE."""

    message: Optional[object] = None
    message_descr: Optional[str] = None
    message_body: Optional[list] = None
    all_headers: Optional[list] = None
    route_header: Optional[str] = None
    via_header: Optional[str] = None
    to_header: Optional[str] = None
    from_header: Optional[str] = None
    request_uri: Optional[str] = None
    resource_priority: Optional[str] = None
    record_route_header: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def _extract_message_data(message, message_descr) -> MessageData:
    return MessageData(
        message=message,
        message_descr=message_descr,
        message_body=extract_all_contents_from_message_body(message),
        all_headers=get_list_of_all_header_fields_from_sip_message(message),
        route_header=clean_up_string(get_header_field_value(message, "Route")),
        via_header=clean_up_string(get_header_field_value(message, "Via")),
        to_header=clean_up_string(get_header_field_value(message, "To")),
        from_header=clean_up_string(get_header_field_value(message, "From")),
        request_uri=(
            message.sip.get("r_uri") if hasattr(message.sip, "r_uri") else None
        ),
        resource_priority=clean_up_string(
            get_header_field_value(message, "Resource-Priority")
        ),
        record_route_header=clean_up_string(
            get_header_field_value(message, "Record-Route")
        ),
    )


def _get_fqdn_or_ip(interface, interfaces_dict):
    if interface in interfaces_dict:
        fqdn = interfaces_dict[interface].get("fqdn")
        ip = interfaces_dict[interface].get("ip")
        if fqdn:
            return fqdn
        else:
            return ip
    return None


def _first_by_method(packets, method):
    return next(
        (
            p
            for p in (packets or [])
            if hasattr(p, "sip")
            and hasattr(p.sip, "method")
            and p.sip.get("method") == method
        ),
        None,
    )


def _first_by_status(packets, status_code, cseq_method=None):
    for p in packets or []:
        if not hasattr(p, "sip"):
            continue
        if p.sip.get("status_code") != status_code:
            continue
        if cseq_method and p.sip.get("cseq_method") != cseq_method:
            continue
        return p
    return None


def _first_http_request(packets, method=None, uri_contains=None, after_timestamp=None):
    """Return the first matching HTTP request, optionally only those after `after_timestamp`."""
    for p in packets or []:
        if not hasattr(p, "http") or not hasattr(p.http, "request_method"):
            continue
        if method and getattr(p.http, "request_method", None) != method:
            continue
        if uri_contains:
            uri = (
                getattr(p.http, "request_full_uri", None)
                or getattr(p.http, "request_uri", None)
                or ""
            )
            if uri_contains not in uri:
                continue
        if after_timestamp is not None and float(p.sniff_timestamp) <= after_timestamp:
            continue
        return p
    return None


def _extract_xml_body(message) -> str:
    for body in extract_all_contents_from_message_body(message):
        if "xml" in body["Content-Type"]:
            return body["body"]
    return ""


def _first_http_response(packets, after_timestamp=None, request=None):
    """Return the first HTTP response, optionally only those after `after_timestamp`.

    When `request` is given, only a response to that exact request is returned
    (matched by the dissector's `http.request_in` frame number), so a response
    to a different request is never mistaken for the answer to an unanswered one.
    """
    for p in packets or []:
        if not hasattr(p, "http") or not hasattr(p.http, "response_code"):
            continue
        if after_timestamp is not None and float(p.sniff_timestamp) <= after_timestamp:
            continue
        if request is not None:
            request_in = getattr(p.http, "request_in", None)
            if request_in is not None and str(request_in) != str(request.number):
                continue
        return p
    return None


def _extract_queue_name_and_fqdn_from_policy_uri(
    uri: str,
) -> tuple[str | None, str | None]:
    """Extract 'policyQueueName' queue name and FQDN from a Policy Store request URI.

    Expected 'policyQueueName' value shape: 'queue_name@/fqdn'
    (e.g. '.../Policies?policyType=OriginationRoutePolicy?policyQueueName=queue1@/SOME_ESRP_FQDN').
    """
    match = re.search(r"policyQueueName=([^&?]+)", uri or "")
    if not match:
        return None, None
    queue_name, _, fqdn = match.group(1).partition("@")
    return queue_name or None, fqdn.lstrip("/") or None


def _request_uri(http_request) -> str:
    if not http_request:
        return ""
    return (
        getattr(http_request.http, "request_full_uri", None)
        or getattr(http_request.http, "request_uri", None)
        or ""
    )


def _get_policy_exchange(
    esrp_to_ps_msgs, ps_to_esrp_msgs, policy_type, after_timestamp=None
):
    """Find ESRP GET <policy_type> request, the Policy Store response to it and the response payload."""
    get_request = _first_http_request(
        esrp_to_ps_msgs,
        method="GET",
        uri_contains=f"policyType={policy_type}",
        after_timestamp=after_timestamp,
    )
    response = _first_http_response(
        ps_to_esrp_msgs,
        after_timestamp=(float(get_request.sniff_timestamp) if get_request else None),
        request=get_request,
    )
    return get_request, response, extract_json_data_from_http(response)


@dataclass
class TestData:
    """All packets and values extracted from the pcap that the INTEROP_001 checks need."""

    esrp_to_ps_origination_policy_pretest_get: Optional[Any] = None
    ps_to_esrp_origination_policy_pretest_ok: Optional[Any] = None
    ps_to_esrp_origination_policy_pretest_payload: Optional[Any] = None
    esrp_to_ps_esrp_notify_policy_get: Optional[Any] = None
    ps_to_esrp_esrp_notify_policy_ok: Optional[Any] = None
    ps_to_esrp_esrp_notify_policy_payload: Optional[Any] = None
    esrp_to_ps_queue_state_policy_get: Optional[Any] = None
    ps_to_esrp_queue_state_policy_ok: Optional[Any] = None
    ps_to_esrp_queue_state_policy_payload: Optional[Any] = None
    esrp_to_ps_service_state_policy_get: Optional[Any] = None
    ps_to_esrp_service_state_policy_ok: Optional[Any] = None
    ps_to_esrp_service_state_policy_payload: Optional[Any] = None
    esrp_to_ps_dequeue_registration_policy_get: Optional[Any] = None
    ps_to_esrp_dequeue_registration_policy_ok: Optional[Any] = None
    ps_to_esrp_dequeue_registration_policy_payload: Optional[Any] = None
    esrp_to_ps_element_state_policy_get: Optional[Any] = None
    ps_to_esrp_element_state_policy_ok: Optional[Any] = None
    ps_to_esrp_element_state_policy_payload: Optional[Any] = None
    osp_to_bcf_invite_data: InviteData = field(default_factory=InviteData)
    bcf_to_osp_100_trying: Optional[Any] = None
    bcf_to_esrp_invite_data: InviteData = field(default_factory=InviteData)
    esrp_to_bcf_100_trying: Optional[Any] = None
    esrp_to_chfe_invite_data: InviteData = field(default_factory=InviteData)
    chfe_to_esrp_100_trying: Optional[Any] = None
    chfe_to_esrp_180_ringing: Optional[Any] = None
    esrp_to_bcf_180_ringing: Optional[Any] = None
    bcf_to_osp_180_ringing: Optional[Any] = None
    chfe_to_esrp_200_ok_data: MessageData = field(default_factory=MessageData)
    esrp_to_bcf_200_ok: Optional[Any] = None
    bcf_to_osp_200_ok: Optional[Any] = None
    bcf_to_osp_ok_data: MessageData = field(default_factory=MessageData)
    osp_to_bcf_ack: Optional[Any] = None
    bcf_to_esrp_ack: Optional[Any] = None
    bcf_to_esrp_ack_data: MessageData = field(default_factory=MessageData)
    esrp_to_chfe_ack: Optional[Any] = None
    osp_to_bcf_bye: Optional[Any] = None
    osp_to_bcf_bye_data: InviteData = field(default_factory=InviteData)
    bcf_to_esrp_bye: Optional[Any] = None
    bcf_to_esrp_bye_data: MessageData = field(default_factory=MessageData)
    esrp_to_chfe_bye_data: MessageData = field(default_factory=MessageData)
    chfe_to_esrp_bye_ok: Optional[Any] = None
    esrp_to_bcf_bye_ok: Optional[Any] = None
    bcf_to_osp_bye_ok: Optional[Any] = None
    bcf_fqdn_or_ip: Optional[str] = None
    is_valid_bcf_to_chfe_media: bool = False
    is_valid_osp_to_bcf_media: bool = False
    esrp_to_ps_origination_policy_get: Optional[Any] = None
    ps_to_esrp_origination_policy_ok: Optional[Any] = None
    ps_to_esrp_origination_policy_payload: Optional[Any] = None
    esrp_to_lis_held_request: Optional[Any] = None
    lis_to_esrp_held_response: Optional[Any] = None
    esrp_to_lis_held_request_xml: str = ""
    lis_to_esrp_held_response_xml: str = ""
    esrp_to_ecrf_find_service_request: Optional[Any] = None
    ecrf_to_esrp_find_service_response: Optional[Any] = None
    esrp_to_ecrf_find_service_request_xml: str = ""
    ecrf_to_esrp_find_service_response_xml: str = ""
    esrp_to_ps_next_hop_policy_get: Optional[Any] = None
    ps_to_esrp_next_hop_policy_ok: Optional[Any] = None
    ps_to_esrp_next_hop_policy_payload: Optional[Any] = None
    chfe_to_lis_held_request: Optional[Any] = None
    lis_to_chfe_held_response: Optional[Any] = None
    chfe_to_lis_held_request_xml: str = ""
    lis_to_chfe_held_response_xml: str = ""
    esrp_fqdn_or_ip: Optional[str] = None
    chfe_fqdn_or_ip: Optional[str] = None
    origination_policy_queue_name: Optional[str] = None
    origination_policy_esrp_fqdn: Optional[str] = None
    next_hop_policy_queue_name: Optional[str] = None
    next_hop_policy_chfe_fqdn: Optional[str] = None
    origination_policy_pretest_queue_name: Optional[str] = None


def get_test_parameters(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
) -> TestData:
    test_data = TestData()

    collector = MessageCollectorService(
        interfaces=[
            "IF_OSP_BCF",
            "IF_BCF_ESRP",
            "IF_ESRP_CHFE",
            "IF_ESRP_PS",
            "IF_ESRP_LIS",
            "IF_ESRP_ECRF-LVF",
            "IF_CHFE_LIS",
        ],
        pcap_service=pcap_service,
        lab_config=lab_config,
        packet_type=[PacketTypeEnum.SIP],
    )

    rtp_collector = MessageCollectorService(
        interfaces=["IF_OSP_BCF", "IF_BCF_CHFE"],
        pcap_service=pcap_service,
        lab_config=lab_config,
        packet_type=[PacketTypeEnum.UDP, PacketTypeEnum.RTP],
    )

    http_collector = MessageCollectorService(
        interfaces=[
            "IF_ESRP_PS",
            "IF_ESRP_LIS",
            "IF_ESRP_ECRF-LVF",
            "IF_CHFE_LIS",
        ],
        pcap_service=pcap_service,
        lab_config=lab_config,
        packet_type=[PacketTypeEnum.HTTP],
    )
    interfaces_dict = lab_config.get_interfaces_data()
    bcf_if = interfaces_dict.get("IF_BCF_ESRP", {})
    test_data.bcf_fqdn_or_ip = [
        v for v in (bcf_if.get("fqdn"), bcf_if.get("ip")) if v
    ] or None
    test_data.esrp_fqdn_or_ip = _get_fqdn_or_ip("IF_ESRP_CHFE", interfaces_dict)
    test_data.chfe_fqdn_or_ip = _get_fqdn_or_ip("IF_CHFE_ESRP", interfaces_dict)

    osp_to_bcf_msgs = collector.get_requests("IF_OSP_BCF")
    bcf_to_osp_msgs = collector.get_responses("IF_OSP_BCF")
    bcf_to_esrp_msgs = collector.get_requests("IF_BCF_ESRP")
    esrp_to_bcf_msgs = collector.get_responses("IF_BCF_ESRP")
    esrp_to_chfe_msgs = collector.get_requests("IF_ESRP_CHFE")
    chfe_to_esrp_msgs = collector.get_responses("IF_ESRP_CHFE")

    # OSP -> BCF
    osp_to_bcf_invite = _first_by_method(osp_to_bcf_msgs, "INVITE")
    test_data.osp_to_bcf_ack = _first_by_method(osp_to_bcf_msgs, "ACK")
    test_data.osp_to_bcf_bye = _first_by_method(osp_to_bcf_msgs, "BYE")

    # BCF -> OSP
    test_data.bcf_to_osp_100_trying = _first_by_status(bcf_to_osp_msgs, "100")
    test_data.bcf_to_osp_180_ringing = _first_by_status(bcf_to_osp_msgs, "180")
    test_data.bcf_to_osp_200_ok = _first_by_status(
        bcf_to_osp_msgs, "200", cseq_method="INVITE"
    )
    test_data.bcf_to_osp_bye_ok = _first_by_status(
        bcf_to_osp_msgs, "200", cseq_method="BYE"
    )

    # BCF -> ESRP
    bcf_to_esrp_invite = _first_by_method(bcf_to_esrp_msgs, "INVITE")
    test_data.bcf_to_esrp_ack = _first_by_method(bcf_to_esrp_msgs, "ACK")
    test_data.bcf_to_esrp_bye = _first_by_method(bcf_to_esrp_msgs, "BYE")

    # ESRP -> BCF
    test_data.esrp_to_bcf_100_trying = _first_by_status(esrp_to_bcf_msgs, "100")
    test_data.esrp_to_bcf_180_ringing = _first_by_status(esrp_to_bcf_msgs, "180")
    test_data.esrp_to_bcf_200_ok = _first_by_status(
        esrp_to_bcf_msgs, "200", cseq_method="INVITE"
    )
    test_data.esrp_to_bcf_bye_ok = _first_by_status(
        esrp_to_bcf_msgs, "200", cseq_method="BYE"
    )

    # ESRP -> CHFE
    esrp_to_chfe_invite = _first_by_method(esrp_to_chfe_msgs, "INVITE")
    test_data.esrp_to_chfe_ack = _first_by_method(esrp_to_chfe_msgs, "ACK")
    esrp_to_chfe_bye = _first_by_method(esrp_to_chfe_msgs, "BYE")

    # CHFE -> ESRP
    test_data.chfe_to_esrp_100_trying = _first_by_status(chfe_to_esrp_msgs, "100")
    test_data.chfe_to_esrp_180_ringing = _first_by_status(chfe_to_esrp_msgs, "180")

    # ESRP -> PS
    esrp_to_ps_msgs = http_collector.get_requests("IF_ESRP_PS")
    ps_to_esrp_msgs = http_collector.get_responses("IF_ESRP_PS")

    # RQ_INTEROP_001 - first OriginationRoutePolicy GET (pre-test sequence)
    (
        test_data.esrp_to_ps_origination_policy_pretest_get,
        test_data.ps_to_esrp_origination_policy_pretest_ok,
        test_data.ps_to_esrp_origination_policy_pretest_payload,
    ) = _get_policy_exchange(esrp_to_ps_msgs, ps_to_esrp_msgs, "OriginationRoutePolicy")

    # RQ_INTEROP_029 - second OriginationRoutePolicy GET (call appearance)
    pretest_get = test_data.esrp_to_ps_origination_policy_pretest_get
    test_data.esrp_to_ps_origination_policy_get = (
        _first_http_request(
            esrp_to_ps_msgs,
            method="GET",
            uri_contains="OriginationRoutePolicy",
            after_timestamp=float(pretest_get.sniff_timestamp),
        )
        if pretest_get
        else None
    )
    test_data.ps_to_esrp_origination_policy_ok = _first_http_response(
        ps_to_esrp_msgs,
        after_timestamp=(
            float(test_data.esrp_to_ps_origination_policy_get.sniff_timestamp)
            if test_data.esrp_to_ps_origination_policy_get
            else None
        ),
        request=test_data.esrp_to_ps_origination_policy_get,
    )

    test_data.ps_to_esrp_origination_policy_payload = extract_json_data_from_http(
        test_data.ps_to_esrp_origination_policy_ok
    )

    (
        test_data.esrp_to_ps_esrp_notify_policy_get,
        test_data.ps_to_esrp_esrp_notify_policy_ok,
        test_data.ps_to_esrp_esrp_notify_policy_payload,
    ) = _get_policy_exchange(esrp_to_ps_msgs, ps_to_esrp_msgs, "ESRPNotify")
    (
        test_data.esrp_to_ps_queue_state_policy_get,
        test_data.ps_to_esrp_queue_state_policy_ok,
        test_data.ps_to_esrp_queue_state_policy_payload,
    ) = _get_policy_exchange(esrp_to_ps_msgs, ps_to_esrp_msgs, "QueueState")
    (
        test_data.esrp_to_ps_element_state_policy_get,
        test_data.ps_to_esrp_element_state_policy_ok,
        test_data.ps_to_esrp_element_state_policy_payload,
    ) = _get_policy_exchange(esrp_to_ps_msgs, ps_to_esrp_msgs, "ElementState")
    (
        test_data.esrp_to_ps_service_state_policy_get,
        test_data.ps_to_esrp_service_state_policy_ok,
        test_data.ps_to_esrp_service_state_policy_payload,
    ) = _get_policy_exchange(esrp_to_ps_msgs, ps_to_esrp_msgs, "ServiceState")
    (
        test_data.esrp_to_ps_dequeue_registration_policy_get,
        test_data.ps_to_esrp_dequeue_registration_policy_ok,
        test_data.ps_to_esrp_dequeue_registration_policy_payload,
    ) = _get_policy_exchange(esrp_to_ps_msgs, ps_to_esrp_msgs, "DequeueRegistration")

    # ESRP -> LIS
    esrp_to_lis_msgs = http_collector.get_requests("IF_ESRP_LIS")
    lis_to_esrp_msgs = http_collector.get_responses("IF_ESRP_LIS")

    test_data.esrp_to_lis_held_request = _first_http_request(
        esrp_to_lis_msgs, method="POST", uri_contains="/location"
    )
    test_data.lis_to_esrp_held_response = _first_http_response(
        lis_to_esrp_msgs,
        after_timestamp=(
            float(test_data.esrp_to_lis_held_request.sniff_timestamp)
            if test_data.esrp_to_lis_held_request
            else None
        ),
        request=test_data.esrp_to_lis_held_request,
    )
    test_data.esrp_to_lis_held_request_xml = _extract_xml_body(
        test_data.esrp_to_lis_held_request
    )
    test_data.lis_to_esrp_held_response_xml = _extract_xml_body(
        test_data.lis_to_esrp_held_response
    )

    # ESRP -> ECRF-LVF
    esrp_to_ecrf_msgs = http_collector.get_requests("IF_ESRP_ECRF-LVF")
    ecrf_to_esrp_msgs = http_collector.get_responses("IF_ESRP_ECRF-LVF")

    test_data.esrp_to_ecrf_find_service_request = _first_http_request(
        esrp_to_ecrf_msgs, method="POST", uri_contains="/LoST"
    )
    test_data.ecrf_to_esrp_find_service_response = _first_http_response(
        ecrf_to_esrp_msgs,
        after_timestamp=(
            float(test_data.esrp_to_ecrf_find_service_request.sniff_timestamp)
            if test_data.esrp_to_ecrf_find_service_request
            else None
        ),
        request=test_data.esrp_to_ecrf_find_service_request,
    )
    test_data.esrp_to_ecrf_find_service_request_xml = _extract_xml_body(
        test_data.esrp_to_ecrf_find_service_request
    )
    test_data.ecrf_to_esrp_find_service_response_xml = _extract_xml_body(
        test_data.ecrf_to_esrp_find_service_response
    )

    # ESRP -> PS (second query, NormalNextHopRoutePolicy for the CHFE queue)
    test_data.esrp_to_ps_next_hop_policy_get = _first_http_request(
        esrp_to_ps_msgs,
        method="GET",
        uri_contains="NormalNextHopRoutePolicy",
        after_timestamp=(
            float(test_data.ecrf_to_esrp_find_service_response.sniff_timestamp)
            if test_data.ecrf_to_esrp_find_service_response
            else None
        ),
    )
    test_data.ps_to_esrp_next_hop_policy_ok = _first_http_response(
        ps_to_esrp_msgs,
        after_timestamp=(
            float(test_data.esrp_to_ps_next_hop_policy_get.sniff_timestamp)
            if test_data.esrp_to_ps_next_hop_policy_get
            else None
        ),
        request=test_data.esrp_to_ps_next_hop_policy_get,
    )

    test_data.ps_to_esrp_next_hop_policy_payload = extract_json_data_from_http(
        test_data.ps_to_esrp_next_hop_policy_ok
    )

    origination_policy_uri = (
        (
            getattr(
                test_data.esrp_to_ps_origination_policy_get.http,
                "request_full_uri",
                None,
            )
            or getattr(
                test_data.esrp_to_ps_origination_policy_get.http, "request_uri", None
            )
            or ""
        )
        if test_data.esrp_to_ps_origination_policy_get
        else ""
    )
    test_data.origination_policy_queue_name, test_data.origination_policy_esrp_fqdn = (
        _extract_queue_name_and_fqdn_from_policy_uri(origination_policy_uri)
    )

    next_hop_policy_uri = (
        (
            getattr(
                test_data.esrp_to_ps_next_hop_policy_get.http, "request_full_uri", None
            )
            or getattr(
                test_data.esrp_to_ps_next_hop_policy_get.http, "request_uri", None
            )
            or ""
        )
        if test_data.esrp_to_ps_next_hop_policy_get
        else ""
    )
    test_data.next_hop_policy_queue_name, test_data.next_hop_policy_chfe_fqdn = (
        _extract_queue_name_and_fqdn_from_policy_uri(next_hop_policy_uri)
    )

    test_data.origination_policy_pretest_queue_name, _ = (
        _extract_queue_name_and_fqdn_from_policy_uri(
            _request_uri(test_data.esrp_to_ps_origination_policy_pretest_get)
        )
    )

    # CHFE -> LIS
    chfe_to_lis_msgs = http_collector.get_requests("IF_CHFE_LIS")
    lis_to_chfe_msgs = http_collector.get_responses("IF_CHFE_LIS")

    test_data.chfe_to_lis_held_request = _first_http_request(
        chfe_to_lis_msgs, method="POST", uri_contains="/location"
    )
    test_data.lis_to_chfe_held_response = _first_http_response(
        lis_to_chfe_msgs,
        after_timestamp=(
            float(test_data.chfe_to_lis_held_request.sniff_timestamp)
            if test_data.chfe_to_lis_held_request
            else None
        ),
        request=test_data.chfe_to_lis_held_request,
    )
    test_data.chfe_to_lis_held_request_xml = _extract_xml_body(
        test_data.chfe_to_lis_held_request
    )
    test_data.lis_to_chfe_held_response_xml = _extract_xml_body(
        test_data.lis_to_chfe_held_response
    )

    if not test_data.chfe_to_esrp_180_ringing and test_data.chfe_to_esrp_100_trying:
        print(
            "⚠️WARNING: CHFE to ESRP 100 Trying found BUT CHFE to ESRP 180 Ringing not found.\n"
            "⚠️This may lead to wrong test scenario results..."
        )

    chfe_to_esrp_200_ok = _first_by_status(
        chfe_to_esrp_msgs, "200", cseq_method="INVITE"
    )
    test_data.chfe_to_esrp_bye_ok = _first_by_status(
        chfe_to_esrp_msgs, "200", cseq_method="BYE"
    )

    # RTP Media
    osp_bcf_media = rtp_collector.get_all("IF_OSP_BCF")
    test_data.is_valid_osp_to_bcf_media = sum(len(lst) for lst in osp_bcf_media) > 2

    bcf_chfe_media = rtp_collector.get_all("IF_BCF_CHFE")
    test_data.is_valid_bcf_to_chfe_media = sum(len(lst) for lst in bcf_chfe_media) > 2

    test_data.osp_to_bcf_invite_data = (
        _extract_invite_data(osp_to_bcf_invite, "OSP to BCF INVITE")
        if osp_to_bcf_invite
        else InviteData(message_descr="OSP to BCF INVITE")
    )
    test_data.osp_to_bcf_bye_data = (
        _extract_invite_data(test_data.osp_to_bcf_bye, "OSP to BCF BYE")
        if test_data.osp_to_bcf_bye
        else InviteData(message_descr="OSP to BCF BYE")
    )
    test_data.bcf_to_esrp_invite_data = (
        _extract_invite_data(bcf_to_esrp_invite, "BCF to ESRP INVITE")
        if bcf_to_esrp_invite
        else InviteData(message_descr="BCF to ESRP INVITE")
    )
    test_data.bcf_to_esrp_ack_data = (
        _extract_message_data(test_data.bcf_to_esrp_ack, "BCF to ESRP ACK")
        if test_data.bcf_to_esrp_ack
        else MessageData(message_descr="BCF to ESRP ACK")
    )
    test_data.bcf_to_esrp_bye_data = (
        _extract_message_data(test_data.bcf_to_esrp_bye, "BCF to ESRP BYE")
        if test_data.bcf_to_esrp_bye
        else MessageData(message_descr="BCF to ESRP BYE")
    )
    test_data.bcf_to_osp_ok_data = (
        _extract_message_data(test_data.bcf_to_osp_200_ok, "BCF to OSP 200 OK")
        if test_data.bcf_to_osp_200_ok
        else MessageData(message_descr="BCF to OSP 200 OK")
    )
    test_data.esrp_to_chfe_invite_data = (
        _extract_invite_data(esrp_to_chfe_invite, "ESRP to CHFE INVITE")
        if esrp_to_chfe_invite
        else InviteData(message_descr="ESRP to CHFE INVITE")
    )

    test_data.esrp_to_chfe_bye_data = (
        _extract_message_data(esrp_to_chfe_bye, "ESRP to CHFE BYE")
        if esrp_to_chfe_bye
        else MessageData(message_descr="ESRP to CHFE BYE")
    )

    test_data.chfe_to_esrp_200_ok_data = (
        _extract_message_data(chfe_to_esrp_200_ok, "CHFE to ESRP 200 OK")
        if chfe_to_esrp_200_ok
        else MessageData(message_descr="CHFE to ESRP 200 OK")
    )

    return test_data


def get_test_names() -> list:
    return [
        # ESRP to Policy Store precondition steps
        "ESRP sends first GET OriginationRoutePolicy to Policy Store (pre-test)",
        "Validate policyQueueName value requested by ESRP for OriginationRoutePolicy (pre-test)",
        "Policy Store sends 200 OK to ESRP for OriginationRoutePolicy request (pre-test)",
        "Validate PolicyArray json format for OriginationRoutePolicy (pre-test)",
        "ESRP sends GET ESRPNotify policy to Policy Store",
        "Policy Store sends 200 OK to ESRP for ESRPNotify request",
        "Validate PolicyArray json format for ESRPNotify",
        "ESRP sends GET QueueState policy to Policy Store",
        "Policy Store sends 200 OK to ESRP for QueueState request",
        "Validate PolicyArray json format for QueueState",
        "ESRP sends GET ElementState policy to Policy Store",
        "Policy Store sends 200 OK to ESRP for ElementState request",
        "Validate PolicyArray json format for ElementState",
        "ESRP sends GET ServiceState policy to Policy Store",
        "Policy Store sends 200 OK to ESRP for ServiceState request",
        "Validate PolicyArray json format for ServiceState",
        "ESRP sends GET DequeueRegistration policy to Policy Store",
        "Policy Store sends 200 OK to ESRP for DequeueRegistration request",
        "Validate PolicyArray json format for DequeueRegistration",
        # OSP messages
        "BCF receives the INVITE from OSP",
        "OSP sends ACK to BCF",
        # BCF messages
        "BCF sends 100 Trying to OSP",
        "BCF sends INVITE to ESRP",
        "BCF sends 180 Ringing to OSP",
        "BCF sends 200 OK to OSP",
        "BCF sends ACK to ESRP",
        # BCF INVITE output checks
        "BCF INVITE: Route header added on top",
        "BCF INVITE: Via header added on top",
        "BCF INVITE: Record-Route header added on top",
        "BCF INVITE: out messages headers preserved",
        "BCF INVITE: 'To' header values preserved",
        "BCF INVITE: 'From' header values preserved",
        "BCF INVITE: 'Request URI' header values preserved",
        "BCF INVITE: 'Resource-Priority' header values preserved",
        "BCF INVITE: out messages body preserved except SDP",
        "BCF INVITE: To header set to urn:service:sos",
        "BCF INVITE: Request-URI set to urn:service:sos",
        "BCF INVITE: Call-Info contains Emergency Call Identifier (CallId)",
        "BCF INVITE: Emergency Call Identifier URN",
        "BCF INVITE: Emergency Call Identifier String ID",
        "BCF INVITE: Emergency Call Identifier FQDN",
        "BCF INVITE: Call-Info contains Incident Tracking Identifier (IncidentId)",
        "BCF INVITE: Incident Tracking Identifier String ID",
        "BCF INVITE: Incident Tracking Identifier FQDN",
        "BCF INVITE: Call-Info contains emergency-source",
        "BCF INVITE: Resource-Priority is esnet value",
        "BCF INVITE: 'Call-Info' was added with value pattern ALPHANUMERIC_UNIQUE_ID@BCF_FQDN with parameter purpose=emergency-source",
        "BCF INVITE: 'Contact' header field must be changed to SIP URI with the BCF FQDN/IP",
        "BCF INVITE: SDP message body must be changed to anchor media",
        "BCF INVITE: Geolocation present",
        # BCF BYE output checks
        "BCF BYE: Route header added on top",
        "BCF BYE: Via header added on top",
        "BCF BYE: Record-Route header added on top",
        "BCF BYE: out messages headers preserved",
        "BCF BYE: 'To' header values preserved",
        "BCF BYE: 'From' header values preserved",
        "BCF BYE: 'Request URI' header values preserved",
        "BCF BYE: 'Resource-Priority' header values preserved",
        # ESRP messages
        "ESRP sends 100 Trying to BCF",
        "ESRP send SIP INVITE to CHFE",
        "ESRP sends 200 OK to BCF",
        "ESRP sends ACK to CHFE",
        # ESRP to Policy Store
        "ESRP sends GET OriginationRoutePolicy to Policy Store",
        "Validate ESRP to Policy Store OriginationRoutePolicy contains device (ESRP) FQDN",
        "Validate policyQueueName value requested by ESRP for OriginationRoutePolicy",
        "ESRP send GET NormalNextHopRoutePolicy to Policy Store",
        "Validate ESRP to Policy Store NormalNextHopRoutePolicy contains device (CHFE) FQDN",
        "Validate policyQueueName value requested by ESRP for NormalNextHopRoutePolicy",
        # ESRP to LIS
        "ESRP sends POST HELD locationRequest to LIS",
        "Validate ESRP contains OSP information",
        "Validate ESRP send valid locationRequest data",
        # ESRP to ECRF-LVF
        "ESRP sends POST LoST findService to ECRF-LVF",
        "Validate ESRP to ECRF-LVF request is not malformed",
        "Validate that PS NextHopRoutePolicy response to ESRP response contains RouteAction",
        # ESRP INVITE output checks
        "ESRP INVITE: Route header added on top",
        "ESRP INVITE: Via header added on top",
        "ESRP INVITE: Record-Route header added on top",
        "ESRP INVITE: Non-variable headers preserved",
        "ESRP INVITE: 'To' header values preserved",
        "ESRP INVITE: 'Request URI' header values preserved",
        "ESRP INVITE: 'Resource-Priority' header values preserved",
        "ESRP INVITE: To header remains urn:service:sos",
        "ESRP INVITE: Request-URI remains urn:service:sos",
        "ESRP INVITE: Emergency Call Identifier (CallId) preserved from BCF",
        "ESRP INVITE: Emergency Call Identifier URN",
        "ESRP INVITE: Emergency Call Identifier String ID",
        "ESRP INVITE: Emergency Call Identifier FQDN",
        "ESRP INVITE: Incident Tracking Identifier (IncidentId) preserved from BCF",
        "ESRP INVITE: Geolocation present",
        "ESRP sends 180 Ringing to BCF",
        # CHFE messages
        "CHFE sends 180 Ringing to ESRP",
        "CHFE sends 200 OK to ESRP",
        # CHFE to LIS
        "CHFE sends POST locationRequest to LIS",
        "Validate CHFE contains OSP information",
        "Validate CHFE send valid locationRequest data",
        # LIS
        "LIS sends 200 OK locationResponse to ESRP",
        "Validate LIS locationResponse to ESRP",
        "LIS sends 200 OK locationResponse to CHFE",
        "Validate LIS locationResponse to CHFE",
        # ESRP BYE output checks
        "ESRP BYE: Route header added on top",
        "ESRP BYE: Via header added on top",
        "ESRP BYE: Record-Route header added on top",
        "ESRP BYE: Non-variable headers preserved",
        "ESRP BYE: 'To' header values preserved",
        "ESRP BYE: 'Request URI' header values preserved",
        "ESRP BYE: 'Resource-Priority' header values preserved",
        # Policy Store
        "Policy Store sends 200 OK to ESRP for OriginationRoutePolicy request",
        "Validate PolicyArray json format for OriginationRoutePolicy",
        "Policy Store sends 200 OK to ESRP for NormalNextHopRoutePolicy request",
        "Validate PolicyArray json format for NormalNextHopRoutePolicy",
        # ECRF-LVF
        "ECRF-LVF sends 200 OK to ESRP",
        "Validate ECRF-LVF http response for findService",
        # Media streams
        "Media stream established between OSP and BCF",
        "Media stream established between BCF and CHFE",
    ]


def get_test_list(
    pcap_service: PcapCaptureService,
    lab_config: LabConfig,
    filtering_options: list[MessageFilter],
    variation: RunVariation,
) -> list:
    test_data = get_test_parameters(pcap_service, lab_config, filtering_options)

    return [
        # --- ESRP to Policy Store precondition steps ---
        TestCheck(
            test_name="ESRP sends first GET OriginationRoutePolicy to Policy Store (pre-test)",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_origination_policy_pretest_get,
                "error": "FAILED -> ESRP did not send GET OriginationRoutePolicy to Policy Store before the call",
            },
        ),
        TestCheck(
            test_name="Validate policyQueueName value requested by ESRP for OriginationRoutePolicy (pre-test)",
            precondition=test_data.esrp_to_ps_origination_policy_pretest_get,
            precondition_error="NOT RUN -> No ESRP GET OriginationRoutePolicy request found",
            test_method=validate_policy_queue_name_requested,
            test_params={
                "queue_name": test_data.origination_policy_pretest_queue_name,
                "policy_type": "OriginationRoutePolicy",
                "expected_policy_queue_name": ESRP_POLICY_QUEUE_NAME,
                "iut_fqdn": test_data.esrp_fqdn_or_ip,
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for OriginationRoutePolicy request (pre-test)",
            precondition=test_data.esrp_to_ps_origination_policy_pretest_get,
            precondition_error="NOT RUN -> No ESRP GET OriginationRoutePolicy request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_origination_policy_pretest_ok.http.response_code
                    if test_data.ps_to_esrp_origination_policy_pretest_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for OriginationRoutePolicy (pre-test)",
            precondition=test_data.ps_to_esrp_origination_policy_pretest_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for OriginationRoutePolicy found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_origination_policy_pretest_payload
            },
        ),
        TestCheck(
            test_name="ESRP sends GET ESRPNotify policy to Policy Store",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_esrp_notify_policy_get,
                "error": "FAILED -> ESRP did not send GET ESRPNotify to Policy Store",
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for ESRPNotify request",
            precondition=test_data.esrp_to_ps_esrp_notify_policy_get,
            precondition_error="NOT RUN -> No ESRP GET ESRPNotify request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_esrp_notify_policy_ok.http.response_code
                    if test_data.ps_to_esrp_esrp_notify_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for ESRPNotify",
            precondition=test_data.ps_to_esrp_esrp_notify_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for ESRPNotify found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_esrp_notify_policy_payload
            },
        ),
        TestCheck(
            test_name="ESRP sends GET QueueState policy to Policy Store",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_queue_state_policy_get,
                "error": "FAILED -> ESRP did not send GET QueueState to Policy Store",
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for QueueState request",
            precondition=test_data.esrp_to_ps_queue_state_policy_get,
            precondition_error="NOT RUN -> No ESRP GET QueueState request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_queue_state_policy_ok.http.response_code
                    if test_data.ps_to_esrp_queue_state_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for QueueState",
            precondition=test_data.ps_to_esrp_queue_state_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for QueueState found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_queue_state_policy_payload
            },
        ),
        TestCheck(
            test_name="ESRP sends GET ElementState policy to Policy Store",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_element_state_policy_get,
                "error": "FAILED -> ESRP did not send GET ElementState to Policy Store",
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for ElementState request",
            precondition=test_data.esrp_to_ps_element_state_policy_get,
            precondition_error="NOT RUN -> No ESRP GET ElementState request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_element_state_policy_ok.http.response_code
                    if test_data.ps_to_esrp_element_state_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for ElementState",
            precondition=test_data.ps_to_esrp_element_state_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for ElementState found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_element_state_policy_payload
            },
        ),
        TestCheck(
            test_name="ESRP sends GET ServiceState policy to Policy Store",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_service_state_policy_get,
                "error": "FAILED -> ESRP did not send GET ServiceState to Policy Store",
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for ServiceState request",
            precondition=test_data.esrp_to_ps_service_state_policy_get,
            precondition_error="NOT RUN -> No ESRP GET ServiceState request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_service_state_policy_ok.http.response_code
                    if test_data.ps_to_esrp_service_state_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for ServiceState",
            precondition=test_data.ps_to_esrp_service_state_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for ServiceState found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_service_state_policy_payload
            },
        ),
        TestCheck(
            test_name="ESRP sends GET DequeueRegistration policy to Policy Store",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_dequeue_registration_policy_get,
                "error": "FAILED -> ESRP did not send GET DequeueRegistration to Policy Store",
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for DequeueRegistration request",
            precondition=test_data.esrp_to_ps_dequeue_registration_policy_get,
            precondition_error="NOT RUN -> No ESRP GET DequeueRegistration request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_dequeue_registration_policy_ok.http.response_code
                    if test_data.ps_to_esrp_dequeue_registration_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for DequeueRegistration",
            precondition=test_data.ps_to_esrp_dequeue_registration_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for DequeueRegistration found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_dequeue_registration_policy_payload
            },
        ),
        # --- OSP messages ---
        TestCheck(
            test_name="BCF receives the INVITE from OSP",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.osp_to_bcf_invite_data.message,
                "error": "FAILED -> BCF did not receive INVITE from OSP",
            },
        ),
        TestCheck(
            test_name="OSP sends ACK to BCF",
            test_method=is_data_present,
            precondition=test_data.bcf_to_osp_200_ok,
            precondition_error="NOT RUN -> No BCF to OSP 200 OK found",
            test_params={
                "test_data": test_data.osp_to_bcf_ack,
                "error": "FAILED -> OSP did not send ACK to BCF",
            },
        ),
        # --- BCF messages ---
        TestCheck(
            test_name="BCF sends 100 Trying to OSP",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.bcf_to_osp_100_trying,
                "error": "FAILED -> BCF did not send 100 Trying to OSP",
            },
        ),
        TestCheck(
            test_name="BCF sends INVITE to ESRP",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.bcf_to_esrp_invite_data.message,
                "error": "FAILED -> BCF did not send INVITE to ESRP",
            },
        ),
        TestCheck(
            test_name="BCF sends 180 Ringing to OSP",
            test_method=is_data_present,
            precondition=test_data.esrp_to_bcf_180_ringing,
            precondition_error="NOT RUN -> No ESRP to BCF 180 Ringing found",
            test_params={
                "test_data": test_data.bcf_to_osp_180_ringing,
                "error": "FAILED -> BCF did not send 180 Ringing to OSP",
            },
        ),
        TestCheck(
            test_name="BCF sends 200 OK to OSP",
            test_method=is_data_present,
            precondition=test_data.esrp_to_bcf_200_ok,
            precondition_error="NOT RUN -> No ESRP to BCF 200 OK found",
            test_params={
                "test_data": test_data.bcf_to_osp_200_ok,
                "error": "FAILED -> BCF did not sends 200 OK to OSP",
            },
        ),
        TestCheck(
            test_name="BCF sends ACK to ESRP",
            test_method=is_data_present,
            precondition=test_data.osp_to_bcf_ack,
            precondition_error="NOT RUN -> No OSP to BCF ACK found",
            test_params={
                "test_data": test_data.bcf_to_esrp_ack,
                "error": "FAILED -> BCF did not send ACK to ESRP",
            },
        ),
        # --- BCF INVITE output checks ---
        TestCheck(
            test_name="BCF INVITE: Route header added on top",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.osp_to_bcf_invite_data.message,
                "output": test_data.bcf_to_esrp_invite_data.message,
                "header_field_name": "Route",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Via header added on top",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.osp_to_bcf_invite_data.message,
                "output": test_data.bcf_to_esrp_invite_data.message,
                "header_field_name": "Via",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Record-Route header added on top",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.osp_to_bcf_invite_data.message,
                "output": test_data.bcf_to_esrp_invite_data.message,
                "header_field_name": "Record-Route",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: out messages headers preserved",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_all_header_fields_are_same,
            test_params={
                "messages": [
                    test_data.osp_to_bcf_invite_data.message,
                    test_data.bcf_to_esrp_invite_data.message,
                ],
                "exception_headers": HEADERS_EXCEPTION_LIST,
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.osp_to_bcf_invite_data,
                        test_data.bcf_to_esrp_invite_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="BCF INVITE: 'To' header values preserved",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.osp_to_bcf_invite_data.to_header,
                "output_values": [
                    test_data.bcf_to_esrp_invite_data.to_header,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: 'From' header values preserved",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_from_unchanged_if_valid_verstat,
            test_params={
                "stimulus": test_data.osp_to_bcf_invite_data.from_header,
                "outputs": [
                    test_data.bcf_to_esrp_invite_data.from_header,
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.bcf_to_esrp_invite_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="BCF INVITE: 'Request URI' header values preserved",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.osp_to_bcf_invite_data.request_uri,
                "output_values": [
                    test_data.bcf_to_esrp_invite_data.request_uri,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: 'Resource-Priority' header values preserved",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_resource_priority_unchanged_if_valid,
            test_params={
                "stimulus_rp": test_data.osp_to_bcf_invite_data.resource_priority,
                "outputs": [
                    test_data.bcf_to_esrp_invite_data.resource_priority,
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.bcf_to_esrp_invite_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="BCF INVITE: out messages body preserved except SDP",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=validate_non_sdp_bodies_preserved,
            test_params={
                "stimulus_message_body_list": test_data.osp_to_bcf_invite_data.message_body,
                "output_message_body_list": test_data.bcf_to_esrp_invite_data.message_body,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: To header set to urn:service:sos",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_urn_service_sos_in_to_header_field,
            test_params={"output": test_data.bcf_to_esrp_invite_data.message},
        ),
        TestCheck(
            test_name="BCF INVITE: Request-URI set to urn:service:sos",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_urn_service_sos_in_request_uri,
            test_params={"output": test_data.bcf_to_esrp_invite_data.message},
        ),
        TestCheck(
            test_name="BCF INVITE: Call-Info contains Emergency Call Identifier (CallId)",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_if_parameter_has_expected_value,
            test_params={
                "parameter_name": "Call-Info purpose=CallId",
                "parameter_value": test_data.bcf_to_esrp_invite_data.call_id,
                "expected_value": "urn:emergency:uid:callid:",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Emergency Call Identifier URN",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_emergency_call_id_urn,
            test_params={
                "emergency_call_id_header": test_data.bcf_to_esrp_invite_data.call_id,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Emergency Call Identifier String ID",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_emergency_call_id_string_id,
            test_params={
                "emergency_call_id_header": test_data.bcf_to_esrp_invite_data.call_id,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Emergency Call Identifier FQDN",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_emergency_call_id_fqdn,
            test_params={
                "emergency_call_id_header": test_data.bcf_to_esrp_invite_data.call_id,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Call-Info contains Incident Tracking Identifier (IncidentId)",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_incident_tracking_id_urn,
            test_params={
                "incident_tracking_id_header": test_data.bcf_to_esrp_invite_data.incident_id,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Incident Tracking Identifier String ID",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_incident_tracking_id_string_id,
            test_params={
                "incident_tracking_id_header": test_data.bcf_to_esrp_invite_data.incident_id,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Incident Tracking Identifier FQDN",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_incident_tracking_id_fqdn,
            test_params={
                "incident_tracking_id_header": test_data.bcf_to_esrp_invite_data.incident_id,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Call-Info contains emergency-source",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.bcf_to_esrp_invite_data.emergency_source,
                "error": "FAILED -> Call-Info purpose=emergency-source not found in BCF output",
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Resource-Priority is esnet value",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_if_parameter_has_one_of_expected_values,
            test_params={
                "parameter_name": "Resource-Priority",
                "parameter_value": test_data.bcf_to_esrp_invite_data.resource_priority,
                "expected_values": ["esnet.0", "esnet.1", "esnet.2"],
            },
        ),
        TestCheck(
            test_name="BCF INVITE: 'Call-Info' was added with value pattern ALPHANUMERIC_UNIQUE_ID@BCF_FQDN with parameter purpose=emergency-source",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=validate_bcf_and_source_id,
            test_params={
                "stimulus_messages": test_data.osp_to_bcf_invite_data.message,
                "bcf_output_messages": test_data.bcf_to_esrp_invite_data.message,
                "source_id_list": test_data.bcf_to_esrp_invite_data.emergency_source,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: 'Contact' header field must be changed to SIP URI with the BCF FQDN/IP",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=validate_contact_header_field,
            test_params={
                "contact": test_data.bcf_to_esrp_invite_data.contact_header,
                "sip_uri": test_data.bcf_to_esrp_invite_data.request_uri,
                "bcf_fqdn_or_ip": test_data.bcf_fqdn_or_ip,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: SDP message body must be changed to anchor media",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=validate_sdp_media_message_body,
            test_params={
                "media_data": test_data.bcf_to_esrp_invite_data.message_body,
                "bcf_fqdn_or_ip": test_data.bcf_fqdn_or_ip,
            },
        ),
        TestCheck(
            test_name="BCF INVITE: Geolocation present",
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP INVITE found",
            test_method=test_geolocation_is_valid,
            test_params={
                "message_data": test_data.bcf_to_esrp_invite_data,
            },
        ),
        # --- BCF BYE output checks ---
        TestCheck(
            test_name="BCF BYE: Route header added on top",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.osp_to_bcf_bye_data.message,
                "output": test_data.bcf_to_esrp_bye_data.message,
                "header_field_name": "Route",
            },
        ),
        TestCheck(
            test_name="BCF BYE: Via header added on top",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.osp_to_bcf_bye_data.message,
                "output": test_data.bcf_to_esrp_bye_data.message,
                "header_field_name": "Via",
            },
        ),
        TestCheck(
            test_name="BCF BYE: Record-Route header added on top",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.osp_to_bcf_bye_data.message,
                "output": test_data.bcf_to_esrp_bye_data.message,
                "header_field_name": "Record-Route",
            },
        ),
        TestCheck(
            test_name="BCF BYE: out messages headers preserved",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_all_header_fields_are_same,
            test_params={
                "messages": [
                    test_data.osp_to_bcf_bye_data.message,
                    test_data.bcf_to_esrp_bye_data.message,
                ],
                "exception_headers": HEADERS_EXCEPTION_LIST,
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.osp_to_bcf_bye_data,
                        test_data.bcf_to_esrp_bye_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="BCF BYE: 'To' header values preserved",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.osp_to_bcf_bye_data.to_header,
                "output_values": [
                    test_data.bcf_to_esrp_bye_data.to_header,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="BCF BYE: 'From' header values preserved",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_from_unchanged_if_valid_verstat,
            test_params={
                "stimulus": test_data.osp_to_bcf_bye_data.from_header,
                "outputs": [
                    test_data.bcf_to_esrp_bye_data.from_header,
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.bcf_to_esrp_bye_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="BCF BYE: 'Request URI' header values preserved",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.osp_to_bcf_bye_data.request_uri,
                "output_values": [
                    test_data.bcf_to_esrp_bye_data.request_uri,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="BCF BYE: 'Resource-Priority' header values preserved",
            precondition=test_data.osp_to_bcf_bye,
            precondition_error="NOT RUN -> No OSP to BCF BYE message found",
            test_method=test_resource_priority_unchanged_if_valid,
            test_params={
                "stimulus_rp": test_data.osp_to_bcf_bye_data.resource_priority,
                "outputs": [
                    test_data.bcf_to_esrp_bye_data.resource_priority,
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.bcf_to_esrp_bye_data,
                    ]
                ],
            },
        ),
        # --- ESRP messages ---
        TestCheck(
            test_name="ESRP sends 100 Trying to BCF",
            test_method=is_data_present,
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF TO ESRP SIP INVITE found",
            test_params={
                "test_data": test_data.esrp_to_bcf_100_trying,
                "error": "FAILED -> ESRP did not send 100 Trying to BCF",
            },
        ),
        TestCheck(
            test_name="ESRP send SIP INVITE to CHFE",
            test_method=is_data_present,
            precondition=test_data.bcf_to_esrp_invite_data.message,
            precondition_error="NOT RUN -> No BCF TO ESRP SIP INVITE found",
            test_params={
                "test_data": test_data.esrp_to_chfe_invite_data.message,
                "error": "FAILED -> ESRP did not send SIP INVITE to CHFE",
            },
        ),
        TestCheck(
            test_name="ESRP sends 200 OK to BCF",
            test_method=is_data_present,
            precondition=test_data.chfe_to_esrp_200_ok_data.message,
            precondition_error="NOT RUN -> No CHFE to ESRP 200 OK found",
            test_params={
                "test_data": test_data.esrp_to_bcf_200_ok,
                "error": "FAILED -> ESRP did not sends 200 OK to BCF",
            },
        ),
        TestCheck(
            test_name="ESRP sends ACK to CHFE",
            test_method=is_data_present,
            precondition=test_data.bcf_to_esrp_ack,
            precondition_error="NOT RUN -> No BCF to ESRP ACK found",
            test_params={
                "test_data": test_data.esrp_to_chfe_ack,
                "error": "FAILED -> ESRP did not send ACK to CHFE",
            },
        ),
        # --- ESRP to Policy Store ---
        TestCheck(
            test_name="ESRP sends GET OriginationRoutePolicy to Policy Store",
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_method=is_data_present,
            test_params={
                "test_data": test_data.esrp_to_ps_origination_policy_get,
                "error": "FAILED -> ESRP did not send GET OriginationRoutePolicy to Policy Store",
            },
        ),
        TestCheck(
            test_name="Validate ESRP to Policy Store OriginationRoutePolicy contains device (ESRP) FQDN",
            precondition=test_data.esrp_to_ps_origination_policy_get,
            precondition_error="NOT RUN -> No ESRP GET OriginationRoutePolicy request found",
            test_method=validate_device_fqdn_in_policy_request,
            test_params={
                "fqdn": test_data.origination_policy_esrp_fqdn,
                "expected_fqdn": test_data.esrp_fqdn_or_ip,
                "device_descr": "ESRP",
            },
        ),
        TestCheck(
            test_name="Validate policyQueueName value requested by ESRP for OriginationRoutePolicy",
            precondition=test_data.esrp_to_ps_origination_policy_get,
            precondition_error="NOT RUN -> No ESRP GET OriginationRoutePolicy request found",
            test_method=validate_policy_queue_name_requested,
            test_params={
                "queue_name": test_data.origination_policy_queue_name,
                "policy_type": "OriginationRoutePolicy",
                "expected_policy_queue_name": ESRP_POLICY_QUEUE_NAME,
                "iut_fqdn": test_data.esrp_fqdn_or_ip,
            },
        ),
        TestCheck(
            test_name="ESRP send GET NormalNextHopRoutePolicy to Policy Store",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_params={
                "test_data": test_data.esrp_to_ps_next_hop_policy_get,
                "error": "FAILED -> ESRP did not send GET NormalNextHopRoutePolicy to Policy Store",
            },
        ),
        TestCheck(
            test_name="Validate ESRP to Policy Store NormalNextHopRoutePolicy contains device (CHFE) FQDN",
            precondition=test_data.esrp_to_ps_next_hop_policy_get,
            precondition_error="NOT RUN -> No ESRP GET NormalNextHopRoutePolicy request found",
            test_method=validate_device_fqdn_in_policy_request,
            test_params={
                "fqdn": test_data.next_hop_policy_chfe_fqdn,
                "expected_fqdn": test_data.chfe_fqdn_or_ip,
                "device_descr": "CHFE",
            },
        ),
        TestCheck(
            test_name="Validate policyQueueName value requested by ESRP for NormalNextHopRoutePolicy",
            precondition=test_data.esrp_to_ps_next_hop_policy_get,
            precondition_error="NOT RUN -> No ESRP GET NormalNextHopRoutePolicy request found",
            test_method=validate_policy_queue_name_requested,
            test_params={
                "queue_name": test_data.next_hop_policy_queue_name,
                "policy_type": "NormalNextHopRoutePolicy",
                "expected_policy_queue_name": CHFE_POLICY_QUEUE_NAME,
                "iut_fqdn": test_data.chfe_fqdn_or_ip,
            },
        ),
        # --- ESRP to LIS ---
        TestCheck(
            test_name="ESRP sends POST HELD locationRequest to LIS",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_params={
                "test_data": test_data.esrp_to_lis_held_request,
                "error": "FAILED -> ESRP did not send POST HELD locationRequest to LIS",
            },
        ),
        TestCheck(
            test_name="Validate ESRP contains OSP information",
            precondition=test_data.esrp_to_lis_held_request,
            precondition_error="NOT RUN -> No ESRP to LIS locationRequest found",
            test_method=validate_chfe_contains_osp_geolocation,
            test_params={
                "chfe_to_lis_request": test_data.esrp_to_lis_held_request,
                "geolocation": test_data.bcf_to_esrp_invite_data.geolocation,
            },
        ),
        TestCheck(
            test_name="Validate ESRP send valid locationRequest data",
            precondition=test_data.esrp_to_lis_held_request,
            precondition_error="NOT RUN -> No ESRP to LIS locationRequest found",
            test_method=validate_held_location_request_xml,
            test_params={
                "xml_body": test_data.esrp_to_lis_held_request_xml,
            },
        ),
        # --- ESRP to ECRF-LVF ---
        TestCheck(
            test_name="ESRP sends POST LoST findService to ECRF-LVF",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_params={
                "test_data": test_data.esrp_to_ecrf_find_service_request,
                "error": "FAILED -> ESRP did not send POST LoST findService to ECRF-LVF",
            },
        ),
        TestCheck(
            test_name="Validate ESRP to ECRF-LVF request is not malformed",
            precondition=test_data.esrp_to_ecrf_find_service_request,
            precondition_error="NOT RUN -> No ESRP to ECRF-LVF findService request found",
            test_method=validate_xml_body,
            test_params={
                "xml_body": test_data.esrp_to_ecrf_find_service_request_xml,
                "message_descr": "ESRP to ECRF-LVF findService request",
            },
        ),
        TestCheck(
            test_name="Validate that PS NextHopRoutePolicy response to ESRP response contains RouteAction",
            precondition=test_data.ps_to_esrp_next_hop_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for NormalNextHopRoutePolicy found",
            test_method=validate_route_action_in_policy_response,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_next_hop_policy_payload
            },
        ),
        # --- ESRP INVITE output checks ---
        TestCheck(
            test_name="ESRP INVITE: Route header added on top",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.bcf_to_esrp_invite_data.message,
                "output": test_data.esrp_to_chfe_invite_data.message,
                "header_field_name": "Route",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Via header added on top",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.bcf_to_esrp_invite_data.message,
                "output": test_data.esrp_to_chfe_invite_data.message,
                "header_field_name": "Via",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Record-Route header added on top",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.bcf_to_esrp_invite_data.message,
                "output": test_data.esrp_to_chfe_invite_data.message,
                "header_field_name": "Record-Route",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Non-variable headers preserved",
            test_method=test_all_header_fields_are_same,
            test_params={
                "messages": [
                    test_data.bcf_to_esrp_invite_data.message,
                    test_data.esrp_to_chfe_invite_data.message,
                ],
                "exception_headers": [
                    h for h in HEADERS_EXCEPTION_LIST if h != "Contact"
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.bcf_to_esrp_invite_data,
                        test_data.esrp_to_chfe_invite_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: 'To' header values preserved",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.bcf_to_esrp_invite_data.to_header,
                "output_values": [
                    test_data.esrp_to_chfe_invite_data.to_header,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: 'Request URI' header values preserved",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.bcf_to_esrp_invite_data.request_uri,
                "output_values": [
                    test_data.esrp_to_chfe_invite_data.request_uri,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: 'Resource-Priority' header values preserved",
            test_method=test_resource_priority_unchanged_if_valid,
            test_params={
                "stimulus_rp": test_data.bcf_to_esrp_invite_data.resource_priority,
                "outputs": [
                    test_data.esrp_to_chfe_invite_data.resource_priority,
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.esrp_to_chfe_invite_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: To header remains urn:service:sos",
            test_method=test_urn_service_sos_in_to_header_field,
            test_params={"output": test_data.esrp_to_chfe_invite_data.message},
        ),
        TestCheck(
            test_name="ESRP INVITE: Request-URI remains urn:service:sos",
            test_method=test_urn_service_sos_in_request_uri,
            test_params={"output": test_data.esrp_to_chfe_invite_data.message},
        ),
        TestCheck(
            test_name="ESRP INVITE: Emergency Call Identifier (CallId) preserved from BCF",
            test_method=is_test_data_the_same,
            test_params={
                "expected_data": test_data.bcf_to_esrp_invite_data.call_id,
                "actual_data": test_data.esrp_to_chfe_invite_data.call_id,
                "error": "Call-Info purpose=CallId changed by ESRP",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Emergency Call Identifier URN",
            test_method=test_emergency_call_id_urn,
            test_params={
                "emergency_call_id_header": test_data.esrp_to_chfe_invite_data.call_id,
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Emergency Call Identifier String ID",
            test_method=test_emergency_call_id_string_id,
            test_params={
                "emergency_call_id_header": test_data.esrp_to_chfe_invite_data.call_id,
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Emergency Call Identifier FQDN",
            test_method=test_emergency_call_id_fqdn,
            test_params={
                "emergency_call_id_header": test_data.esrp_to_chfe_invite_data.call_id,
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Incident Tracking Identifier (IncidentId) preserved from BCF",
            test_method=is_test_data_the_same,
            test_params={
                "expected_data": test_data.bcf_to_esrp_invite_data.incident_id,
                "actual_data": test_data.esrp_to_chfe_invite_data.incident_id,
                "error": "Call-Info purpose=IncidentId changed by ESRP",
            },
        ),
        TestCheck(
            test_name="ESRP INVITE: Geolocation present",
            test_method=test_geolocation_is_valid,
            test_params={
                "message_data": test_data.esrp_to_chfe_invite_data,
            },
        ),
        TestCheck(
            test_name="ESRP sends 180 Ringing to BCF",
            test_method=is_data_present,
            precondition=test_data.chfe_to_esrp_180_ringing,
            precondition_error="NOT RUN -> No CHFE to ESRP 180 Ringing found",
            test_params={
                "test_data": test_data.esrp_to_bcf_180_ringing,
                "error": "FAILED -> ESRP did not send 180 Ringing to BCF",
            },
        ),
        # --- CHFE messages ---
        TestCheck(
            test_name="CHFE sends 180 Ringing to ESRP",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_params={
                "test_data": test_data.chfe_to_esrp_180_ringing,
                "error": "FAILED -> CHFE did not send 180 Ringing to ESRP",
            },
        ),
        TestCheck(
            test_name="CHFE sends 200 OK to ESRP",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_params={
                "test_data": test_data.chfe_to_esrp_200_ok_data.message,
                "error": "FAILED -> CHFE did not sends 200 OK to ESRP",
            },
        ),
        # --- CHFE to LIS ---
        TestCheck(
            test_name="CHFE sends POST locationRequest to LIS",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_invite_data.message,
            precondition_error="NOT RUN -> No ESRP to CHFE SIP INVITE found",
            test_params={
                "test_data": test_data.chfe_to_lis_held_request,
                "error": "FAILED -> CHFE did not send POST locationRequest to LIS",
            },
        ),
        TestCheck(
            test_name="Validate CHFE contains OSP information",
            precondition=test_data.chfe_to_lis_held_request,
            precondition_error="NOT RUN -> No CHFE to LIS locationRequest found",
            test_method=validate_chfe_contains_osp_geolocation,
            test_params={
                "chfe_to_lis_request": test_data.chfe_to_lis_held_request,
                "geolocation": test_data.esrp_to_chfe_invite_data.geolocation,
            },
        ),
        TestCheck(
            test_name="Validate CHFE send valid locationRequest data",
            precondition=test_data.chfe_to_lis_held_request,
            precondition_error="NOT RUN -> No CHFE to LIS locationRequest found",
            test_method=validate_held_location_request_xml,
            test_params={
                "xml_body": test_data.chfe_to_lis_held_request_xml,
            },
        ),
        # --- LIS ---
        TestCheck(
            test_name="LIS sends 200 OK locationResponse to ESRP",
            precondition=test_data.esrp_to_lis_held_request,
            precondition_error="NOT RUN -> No ESRP to LIS locationRequest found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.lis_to_esrp_held_response.http.response_code
                    if test_data.lis_to_esrp_held_response
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate LIS locationResponse to ESRP",
            precondition=test_data.lis_to_esrp_held_response,
            precondition_error="NOT RUN -> No LIS locationResponse to ESRP found",
            test_method=validate_held_location_response_xml,
            test_params={"xml_body": test_data.lis_to_esrp_held_response_xml},
        ),
        TestCheck(
            test_name="LIS sends 200 OK locationResponse to CHFE",
            precondition=test_data.chfe_to_lis_held_request,
            precondition_error="NOT RUN -> No CHFE to LIS locationRequest found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.lis_to_chfe_held_response.http.response_code
                    if test_data.lis_to_chfe_held_response
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate LIS locationResponse to CHFE",
            precondition=test_data.lis_to_chfe_held_response,
            precondition_error="NOT RUN -> No LIS locationResponse to CHFE found",
            test_method=validate_held_location_response_xml,
            test_params={"xml_body": test_data.lis_to_chfe_held_response_xml},
        ),
        # --- ESRP BYE output checks ---
        TestCheck(
            test_name="ESRP BYE: Route header added on top",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.bcf_to_esrp_bye_data.message,
                "output": test_data.esrp_to_chfe_bye_data.message,
                "header_field_name": "Route",
            },
        ),
        TestCheck(
            test_name="ESRP BYE: Via header added on top",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.bcf_to_esrp_bye_data.message,
                "output": test_data.esrp_to_chfe_bye_data.message,
                "header_field_name": "Via",
            },
        ),
        TestCheck(
            test_name="ESRP BYE: Record-Route header added on top",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_adding_header_field_on_top_of_its_section,
            test_params={
                "stimulus": test_data.bcf_to_esrp_bye_data.message,
                "output": test_data.esrp_to_chfe_bye_data.message,
                "header_field_name": "Record-Route",
            },
        ),
        TestCheck(
            test_name="ESRP BYE: Non-variable headers preserved",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_all_header_fields_are_same,
            test_params={
                "messages": [
                    test_data.bcf_to_esrp_bye_data.message,
                    test_data.esrp_to_chfe_bye_data.message,
                ],
                "exception_headers": [
                    h for h in HEADERS_EXCEPTION_LIST if h != "Contact"
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.bcf_to_esrp_bye_data,
                        test_data.esrp_to_chfe_bye_data,
                    ]
                ],
            },
        ),
        TestCheck(
            test_name="ESRP BYE: 'To' header values preserved",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.bcf_to_esrp_bye_data.to_header,
                "output_values": [
                    test_data.esrp_to_chfe_bye_data.to_header,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="ESRP BYE: 'Request URI' header values preserved",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_header_unchanged_if_equals,
            test_params={
                "stimulus_value": test_data.bcf_to_esrp_bye_data.request_uri,
                "output_values": [
                    test_data.esrp_to_chfe_bye_data.request_uri,
                ],
                "expected_value": "urn:service:sos",
            },
        ),
        TestCheck(
            test_name="ESRP BYE: 'Resource-Priority' header values preserved",
            precondition=test_data.bcf_to_esrp_bye_data.message,
            precondition_error="NOT RUN -> No BCF to ESRP BYE message found",
            test_method=test_resource_priority_unchanged_if_valid,
            test_params={
                "stimulus_rp": test_data.bcf_to_esrp_bye_data.resource_priority,
                "outputs": [
                    test_data.esrp_to_chfe_bye_data.resource_priority,
                ],
                "message_descriptions_list": [
                    msg.message_descr
                    for msg in [
                        test_data.esrp_to_chfe_bye_data,
                    ]
                ],
            },
        ),
        # --- Policy Store ---
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for OriginationRoutePolicy request",
            precondition=test_data.esrp_to_ps_origination_policy_get,
            precondition_error="NOT RUN -> No ESRP GET OriginationRoutePolicy request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_origination_policy_ok.http.response_code
                    if test_data.ps_to_esrp_origination_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for OriginationRoutePolicy",
            precondition=test_data.ps_to_esrp_origination_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for OriginationRoutePolicy found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_origination_policy_payload
            },
        ),
        TestCheck(
            test_name="Policy Store sends 200 OK to ESRP for NormalNextHopRoutePolicy request",
            precondition=test_data.esrp_to_ps_next_hop_policy_get,
            precondition_error="NOT RUN -> No ESRP GET NormalNextHopRoutePolicy request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ps_to_esrp_next_hop_policy_ok.http.response_code
                    if test_data.ps_to_esrp_next_hop_policy_ok
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate PolicyArray json format for NormalNextHopRoutePolicy",
            precondition=test_data.ps_to_esrp_next_hop_policy_ok,
            precondition_error="NOT RUN -> No Policy Store 200 OK for NormalNextHopRoutePolicy found",
            test_method=test_policy_array_elements_are_valid,
            test_params={
                "policy_store_data": test_data.ps_to_esrp_next_hop_policy_payload
            },
        ),
        # --- ECRF-LVF ---
        TestCheck(
            test_name="ECRF-LVF sends 200 OK to ESRP",
            precondition=test_data.esrp_to_ecrf_find_service_request,
            precondition_error="NOT RUN -> No ESRP to ECRF-LVF findService request found",
            test_method=validate_response_code_class,
            test_params={
                "expected_response_code_class": "2xx",
                "response_code": (
                    test_data.ecrf_to_esrp_find_service_response.http.response_code
                    if test_data.ecrf_to_esrp_find_service_response
                    else None
                ),
            },
        ),
        TestCheck(
            test_name="Validate ECRF-LVF http response for findService",
            precondition=test_data.ecrf_to_esrp_find_service_response,
            precondition_error="NOT RUN -> No ECRF-LVF response to ESRP findService request found",
            test_method=test_http_lost_find_service_response,
            test_params={
                "stimulus_xml": test_data.esrp_to_ecrf_find_service_request_xml,
                "output_xml": test_data.ecrf_to_esrp_find_service_response_xml,
            },
        ),
        # --- Media streams ---
        TestCheck(
            test_name="Media stream established between OSP and BCF",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_ack,
            precondition_error="NOT RUN -> NO ESRP to CHFE ACK found",
            test_params={
                "test_data": test_data.is_valid_osp_to_bcf_media,
                "error": "FAILED -> No bidirectional media stream found between OSP and BCF",
            },
        ),
        TestCheck(
            test_name="Media stream established between BCF and CHFE",
            test_method=is_data_present,
            precondition=test_data.esrp_to_chfe_ack,
            precondition_error="NOT RUN -> NO ESRP to CHFE ACK found",
            test_params={
                "test_data": test_data.is_valid_bcf_to_chfe_media,
                "error": "FAILED -> No bidirectional media stream found between BCF and CHFE",
            },
        ),
    ]
