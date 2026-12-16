from dataclasses import dataclass
from typing import Optional

from pyshark.packet.packet import Packet

from checks.general.checks import is_data_present, is_test_data_the_same
from checks.sip.header_field_checks.checks import validate_embedded_uri_header_escaping
from services.aux_services.message_services import extract_embedded_uri_header
from services.aux_services.sip_msg_body_services import extract_media_attributes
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
from tests.CHFE_020.constants import (
    FAILED_DUPLICATE_REPLACES_PARAMS,
    FAILED_NO_CONFERENCE_ACK,
    FAILED_NO_CONFERENCE_ID_INVITE,
    FAILED_NO_CONFERENCE_INVITE,
    FAILED_NO_INITIAL_CALL_OK,
    FAILED_NO_REFER,
    FAILED_NO_REPLACES,
    FAILED_NO_REPLACES_FROM_TAG,
    FAILED_NO_REPLACES_TO_TAG,
    FAILED_NO_SDP_MEDIA,
    FAILED_WRONG_CONFERENCE_URI,
    FEATURE_TAG_AUDIO,
    FEATURE_TAG_TEXT,
    FEATURE_TAG_VIDEO,
    NO_STIMULUS_NOT_RUN,
    NOT_RUN_NO_BRIDGE_OK,
    NOT_RUN_NO_BRIDGE_REDIRECT,
    SIP_URI_SCHEMES,
    VARIATIONS,
)


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter]
):
    """
    Method to retrieve all required filtering params to work with the pcap file
    :param filtering_options: list of MessageFilter
    :param lab_config: LabConfig instance
    :return: Tuple of filtering parameters (stimulus_src_ip, stimulus_dst_ip,
        out_src_ip, out_dst_ip)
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

    return (
        stimulus_src_ip,
        stimulus_dst_ip,
        out_src_ip,
        out_dst_ip,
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
    stimulus_call_id: Optional[str] = None
    stimulus_from_tag: Optional[str] = None
    stimulus_from_uri: Optional[str] = None
    chfe_esrp_200_message: Optional[Packet] = None
    chfe_esrp_200_to_tag: Optional[str] = None
    sdp_media_types: Optional[list[str]] = None
    chfe_invite_message: Optional[Packet] = None
    bridge_redirect_message: Optional[Packet] = None
    bridge_redirect_contact_uri: Optional[str] = None
    conference_invite_message: Optional[Packet] = None
    conference_invite_request_uri: Optional[str] = None
    bridge_invite_ok_message: Optional[Packet] = None
    conference_ack_message: Optional[Packet] = None
    chfe_brg_sip_refer_message: Optional[Packet] = None
    refer_to: Optional[str] = None
    refer_to_uri: Optional[str] = None
    refer_to_target_uri: Optional[str] = None
    refer_to_params: Optional[dict] = None
    replaces_call_id: Optional[str] = None
    replaces_from_tag: Optional[str] = None
    replaces_to_tag: Optional[str] = None
    replaces_duplicate_params: Optional[list[str]] = None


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
    ) = get_filter_parameters(lab_config, filtering_options)

    fetcher = PacketFetcher(pcap_service)
    fetcher.add_route("esrp_chfe", stimulus_src_ip, stimulus_dst_ip)
    fetcher.add_route("chfe_bridge", out_src_ip, out_dst_ip)

    data: dict = {}

    # --- Step 1: initial call SIP INVITE ESRP -> CHFE (stimulus) ------------------

    stimulus_message, stimulus_ts = fetcher.get_first_sip_invite(
        "esrp_chfe", return_timestamp=True
    )
    data["stimulus_message"] = stimulus_message

    if not stimulus_message:
        return TestData(**data)

    stimulus_msg = SipMessage.from_packet(stimulus_message)
    stimulus_call_id = stimulus_msg.call_id
    data["stimulus_call_id"] = str(stimulus_call_id) if stimulus_call_id else None

    from_header = stimulus_msg.from_
    data["stimulus_from_tag"] = from_header.tag if from_header else None
    data["stimulus_from_uri"] = from_header.uri if from_header else None

    # --- Step 2: CHFE answers the initial call ------------------------------------

    chfe_esrp_200_message, chfe_esrp_200_ts = fetcher.get_first_sip_ok(
        "chfe_esrp",
        call_id=stimulus_call_id,
        after_timestamp=stimulus_ts,
        return_timestamp=True,
    )
    data["chfe_esrp_200_message"] = chfe_esrp_200_message

    if not chfe_esrp_200_message:
        return TestData(**data)

    data["chfe_esrp_200_to_tag"] = SipMessage.from_packet(chfe_esrp_200_message).to.tag

    sdp_media_attributes = extract_media_attributes(chfe_esrp_200_message)
    media_types = (
        sdp_media_attributes.get("media_type") if sdp_media_attributes else None
    )
    if isinstance(media_types, str):
        media_types = [media_types]
    data["sdp_media_types"] = [
        str(media_type).lower() for media_type in media_types or []
    ]

    # --- Step 3: CHFE sends SIP INVITE to BRIDGE conference factory ---------------

    chfe_invite_message, chfe_invite_ts = fetcher.get_first_sip_invite(
        "chfe_bridge", after_timestamp=chfe_esrp_200_ts, return_timestamp=True
    )
    data["chfe_invite_message"] = chfe_invite_message

    if not chfe_invite_message:
        return TestData(**data)

    # --- Step 4: BRIDGE redirects to the conference (302, Contact: conference URI) -

    bridge_redirect_message, bridge_redirect_ts = fetcher.get_first_sip(
        "bridge_chfe",
        after_timestamp=chfe_invite_ts,
        call_id=SipMessage.from_packet(chfe_invite_message).call_id,
        cseq_method="INVITE",
        status_code="302",
        return_timestamp=True,
    )
    data["bridge_redirect_message"] = bridge_redirect_message

    if not bridge_redirect_message:
        return TestData(**data)

    redirect_msg = SipMessage.from_packet(bridge_redirect_message)
    contact_raw = redirect_msg.contact[0].raw if redirect_msg.contact else None
    # TODO: Workaround. SipMessage Contact.uri drops ';transport=tcp'
    if not contact_raw:
        contact_uri = None
    elif "<" in contact_raw:
        contact_uri = contact_raw.partition("<")[2].partition(">")[0].strip()
    else:
        contact_uri = contact_raw.partition(";")[0].strip()
    data["bridge_redirect_contact_uri"] = contact_uri

    # --- Step 5: CHFE sends SIP INVITE to the conference URI from SIP 302 ---------

    conference_invite_message, conference_invite_ts = fetcher.get_first_sip_invite(
        "chfe_bridge", after_timestamp=bridge_redirect_ts, return_timestamp=True
    )
    data["conference_invite_message"] = conference_invite_message

    if not conference_invite_message:
        return TestData(**data)

    conference_invite_msg = SipMessage.from_packet(conference_invite_message)
    data["conference_invite_request_uri"] = conference_invite_msg.request_line.uri
    conference_invite_branch = (
        conference_invite_msg.via[0].branch if conference_invite_msg.via else None
    )

    # --- Step 6: BRIDGE answers exactly that SIP INVITE (same Via branch) ----------

    bridge_invite_ok_message, bridge_invite_ok_ts = fetcher.get_first_sip_ok(
        "bridge_chfe",
        after_timestamp=conference_invite_ts,
        branch=conference_invite_branch,
        cseq_method="INVITE",
        return_timestamp=True,
    )
    data["bridge_invite_ok_message"] = bridge_invite_ok_message

    if not bridge_invite_ok_message:
        return TestData(**data)

    # --- Step 7: CHFE confirms the dialog with SIP ACK (conference established) ----

    # ACK to 2xx is a separate transaction with its own branch: match by Call-ID
    conference_ack_message, conference_ack_ts = fetcher.get_first_sip_ack(
        "chfe_bridge",
        after_timestamp=bridge_invite_ok_ts,
        call_id=conference_invite_msg.call_id,
        return_timestamp=True,
    )
    data["conference_ack_message"] = conference_ack_message

    if not conference_ack_message:
        return TestData(**data)

    # --- Step 8: CHFE sends SIP REFER to BRIDGE -----------------------------------

    chfe_brg_sip_refer_message = fetcher.get_first_sip_refer(
        "chfe_bridge", after_timestamp=conference_ack_ts
    )
    data["chfe_brg_sip_refer_message"] = chfe_brg_sip_refer_message

    if not chfe_brg_sip_refer_message:
        return TestData(**data)

    refer_msg = SipMessage.from_packet(chfe_brg_sip_refer_message)
    refer_to_header = refer_msg.refer_to[0] if refer_msg.refer_to else None
    refer_to = data["refer_to"] = refer_to_header.raw if refer_to_header else None
    data["refer_to_uri"] = refer_to_header.uri if refer_to_header else None
    data["refer_to_target_uri"] = (
        refer_to_header.uri.partition("?")[0]
        if refer_to_header and refer_to_header.uri
        else None
    )
    # Feature tag names are case-insensitive
    data["refer_to_params"] = (
        {name.lower(): value for name, value in refer_to_header.params.items()}
        if refer_to_header and refer_to_header.params
        else None
    )

    replaces_call_id, replaces_params, replaces_duplicate_params = (
        extract_embedded_uri_header(refer_to, "Replaces")
    )
    data["replaces_call_id"] = replaces_call_id
    data["replaces_from_tag"] = replaces_params.get("from-tag")
    data["replaces_to_tag"] = replaces_params.get("to-tag")
    data["replaces_duplicate_params"] = replaces_duplicate_params

    return TestData(**data)


def get_test_names() -> list:
    return [
        "Verify CHFE sends SIP REFER to BRIDGE after the conference is established",
        "Verify SIP REFER contains 'Refer-To' header field with SIP URI",
        "Verify 'Refer-To' header field SIP URI matches 'From' URI of the initial SIP INVITE",
        "Verify 'Refer-To' header field contains feature tag ';audio'",
        "Verify 'Refer-To' header field contains feature tag ';video'",
        "Verify 'Refer-To' header field contains feature tag ';text'",
        "Verify 'Refer-To' header field feature tag matches SDP media of the initial call",
        "Verify 'Refer-To' header field contains escaped 'Replaces' header field value",
        "Verify 'Replaces' header field contains Call-ID of the initial SIP INVITE",
        "Verify 'Replaces' header field contains 'from-tag' matching 'To' tag of SIP 200 OK for the initial SIP INVITE",
        "Verify 'Replaces' header field contains 'to-tag' matching 'From' tag of the initial SIP INVITE",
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

    # Test system (ESRP, BRIDGE) messages: missing -> NOT RUN
    # CHFE (IUT) messages: missing -> FAILED
    has_stimulus = test_data.stimulus_message is not None
    has_initial_call_ok = has_stimulus and test_data.chfe_esrp_200_message is not None
    has_conference_invite = (
        has_initial_call_ok and test_data.chfe_invite_message is not None
    )
    has_bridge_redirect = (
        has_conference_invite
        and test_data.bridge_redirect_message is not None
        and bool(test_data.bridge_redirect_contact_uri)
    )
    has_conference_id_invite = (
        has_bridge_redirect and test_data.conference_invite_message is not None
    )
    has_correct_conference_uri = (
        has_conference_id_invite
        and test_data.conference_invite_request_uri
        == test_data.bridge_redirect_contact_uri
    )
    has_bridge_ok = (
        has_correct_conference_uri and test_data.bridge_invite_ok_message is not None
    )
    has_conference_ack = has_bridge_ok and test_data.conference_ack_message is not None
    has_refer = has_conference_ack and test_data.chfe_brg_sip_refer_message is not None
    has_sdp_media = has_refer and bool(test_data.sdp_media_types)
    has_replaces = has_refer and test_data.replaces_call_id is not None
    has_unique_replaces_params = (
        has_replaces and not test_data.replaces_duplicate_params
    )
    has_replaces_from_tag = has_unique_replaces_params and bool(
        test_data.replaces_from_tag
    )
    has_replaces_to_tag = has_unique_replaces_params and bool(test_data.replaces_to_tag)

    refer_to_uri = test_data.refer_to_uri or ""
    refer_to_params = test_data.refer_to_params or {}
    sdp_media_types = test_data.sdp_media_types or []

    def precondition_error(conditions: list[tuple[bool, str]]) -> str:
        """Error of the first unmet condition, in order."""
        return next((error for met, error in conditions if not met), "")

    # INVITE -> 302 -> INVITE to the conference URI -> 200 OK -> ACK
    conference_conditions = [
        (has_stimulus, NO_STIMULUS_NOT_RUN),
        (has_initial_call_ok, FAILED_NO_INITIAL_CALL_OK),
        (has_conference_invite, FAILED_NO_CONFERENCE_INVITE),
        (has_bridge_redirect, NOT_RUN_NO_BRIDGE_REDIRECT),
        (has_conference_id_invite, FAILED_NO_CONFERENCE_ID_INVITE),
        (
            has_correct_conference_uri,
            FAILED_WRONG_CONFERENCE_URI.format(
                expected=test_data.bridge_redirect_contact_uri,
                actual=test_data.conference_invite_request_uri,
            ),
        ),
        (has_bridge_ok, NOT_RUN_NO_BRIDGE_OK),
        (has_conference_ack, FAILED_NO_CONFERENCE_ACK),
    ]
    refer_conditions = [*conference_conditions, (has_refer, FAILED_NO_REFER)]
    sdp_media_conditions = [*refer_conditions, (has_sdp_media, FAILED_NO_SDP_MEDIA)]
    replaces_conditions = [*refer_conditions, (has_replaces, FAILED_NO_REPLACES)]
    replaces_value_conditions = [
        *replaces_conditions,
        (
            has_unique_replaces_params,
            FAILED_DUPLICATE_REPLACES_PARAMS.format(
                params=test_data.replaces_duplicate_params
            ),
        ),
    ]
    replaces_from_tag_conditions = [
        *replaces_value_conditions,
        (has_replaces_from_tag, FAILED_NO_REPLACES_FROM_TAG),
    ]
    replaces_to_tag_conditions = [
        *replaces_value_conditions,
        (has_replaces_to_tag, FAILED_NO_REPLACES_TO_TAG),
    ]

    refer_fields = {
        "precondition": has_refer,
        "precondition_error": precondition_error(refer_conditions),
    }
    replaces_fields = {
        "precondition": has_replaces,
        "precondition_error": precondition_error(replaces_conditions),
    }
    replaces_value_fields = {
        "precondition": has_unique_replaces_params,
        "precondition_error": precondition_error(replaces_value_conditions),
    }

    # --- SIP REFER after the conference is established ----------------------------

    check_list = [
        TestCheck(
            test_name="Verify CHFE sends SIP REFER to BRIDGE after the conference is established",
            test_method=is_data_present,
            precondition=has_conference_ack,
            precondition_error=precondition_error(conference_conditions),
            test_params={
                "test_data": has_refer,
                "error": FAILED_NO_REFER,
            },
        ),
        TestCheck(
            test_name="Verify SIP REFER contains 'Refer-To' header field with SIP URI",
            test_method=is_data_present,
            **refer_fields,
            test_params={
                "test_data": refer_to_uri.lower().startswith(SIP_URI_SCHEMES),
                "error": (
                    "FAILED -> SIP REFER has no 'Refer-To' header field with SIP URI. "
                    f"Actual 'Refer-To': {test_data.refer_to!r}"
                ),
            },
        ),
        TestCheck(
            test_name="Verify 'Refer-To' header field SIP URI matches 'From' URI of the initial SIP INVITE",
            test_method=is_test_data_the_same,
            **refer_fields,
            test_params={
                "expected_data": test_data.stimulus_from_uri,
                "actual_data": test_data.refer_to_target_uri,
            },
        ),
    ]

    # --- Variation-specific feature tag -------------------------------------------

    if variation_number == 1:
        check_list.append(
            TestCheck(
                test_name="Verify 'Refer-To' header field contains feature tag ';audio'",
                test_method=is_data_present,
                **refer_fields,
                test_params={
                    "test_data": FEATURE_TAG_AUDIO in refer_to_params,
                    "error": (
                        f"FAILED -> 'Refer-To' header field does not contain feature tag "
                        f"';{FEATURE_TAG_AUDIO}'. Actual 'Refer-To' params: {list(refer_to_params)}"
                    ),
                },
            )
        )
    elif variation_number == 2:
        check_list.append(
            TestCheck(
                test_name="Verify 'Refer-To' header field contains feature tag ';video'",
                test_method=is_data_present,
                **refer_fields,
                test_params={
                    "test_data": FEATURE_TAG_VIDEO in refer_to_params,
                    "error": (
                        f"FAILED -> 'Refer-To' header field does not contain feature tag "
                        f"';{FEATURE_TAG_VIDEO}'. Actual 'Refer-To' params: {list(refer_to_params)}"
                    ),
                },
            )
        )
    elif variation_number == 3:
        check_list.append(
            TestCheck(
                test_name="Verify 'Refer-To' header field contains feature tag ';text'",
                test_method=is_data_present,
                **refer_fields,
                test_params={
                    "test_data": FEATURE_TAG_TEXT in refer_to_params,
                    "error": (
                        f"FAILED -> 'Refer-To' header field does not contain feature tag "
                        f"';{FEATURE_TAG_TEXT}'. Actual 'Refer-To' params: {list(refer_to_params)}"
                    ),
                },
            )
        )

    # --- Feature tag matches SDP media, Replaces ----------------------------------

    check_list.extend(
        [
            TestCheck(
                test_name="Verify 'Refer-To' header field feature tag matches SDP media of the initial call",
                test_method=is_data_present,
                precondition=has_sdp_media,
                precondition_error=precondition_error(sdp_media_conditions),
                test_params={
                    "test_data": all(
                        media_type in refer_to_params for media_type in sdp_media_types
                    ),
                    "error": (
                        f"FAILED -> 'Refer-To' header field feature tags do not match SDP media "
                        f"{sdp_media_types} of the initial call. "
                        f"Actual 'Refer-To' params: {list(refer_to_params)}"
                    ),
                },
            ),
            TestCheck(
                test_name="Verify 'Refer-To' header field contains escaped 'Replaces' header field value",
                test_method=validate_embedded_uri_header_escaping,
                **replaces_fields,
                test_params={
                    "uri": test_data.refer_to,
                    "header_name": "Replaces",
                },
            ),
            TestCheck(
                test_name="Verify 'Replaces' header field contains Call-ID of the initial SIP INVITE",
                test_method=is_test_data_the_same,
                **replaces_value_fields,
                test_params={
                    "expected_data": test_data.stimulus_call_id,
                    "actual_data": test_data.replaces_call_id,
                },
            ),
            TestCheck(
                test_name="Verify 'Replaces' header field contains 'from-tag' matching 'To' tag of SIP 200 OK for the initial SIP INVITE",
                test_method=is_test_data_the_same,
                precondition=has_replaces_from_tag,
                precondition_error=precondition_error(replaces_from_tag_conditions),
                test_params={
                    "expected_data": test_data.chfe_esrp_200_to_tag,
                    "actual_data": test_data.replaces_from_tag,
                },
            ),
            TestCheck(
                test_name="Verify 'Replaces' header field contains 'to-tag' matching 'From' tag of the initial SIP INVITE",
                test_method=is_test_data_the_same,
                precondition=has_replaces_to_tag,
                precondition_error=precondition_error(replaces_to_tag_conditions),
                test_params={
                    "expected_data": test_data.stimulus_from_tag,
                    "actual_data": test_data.replaces_to_tag,
                },
            ),
        ]
    )

    return check_list
