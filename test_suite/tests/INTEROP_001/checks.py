import re

from services.aux_services.aux_services import is_valid_http_https_url
from services.aux_services.json_services import (
    is_valid_fqdn,
    get_json,
    decode_base64url,
)
from services.aux_services.message_services import (
    validate_policy_array_elements,
)
from services.aux_services.sip_msg_body_services import is_valid_pidf_lo
from services.aux_services.xml_services import is_valid_xml


def test_geolocation_is_valid(message_data) -> str:
    """
    Validates that the Geolocation header references a valid location.

    If the value is an HTTP/HTTPS URL, it is accepted as-is.
    If it is a CID reference (e.g. '<cid:id@host>'), the matching body part is
    located by Content-ID and its content is validated as a PIDF-LO document.

    :param message_data: InviteData or MessageData instance containing the
                         geolocation header value and the parsed message body parts.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        geolocation_value = message_data.geolocation
        assert geolocation_value, "FAILED -> Geolocation not found in message data"

        geolocation_value = str(geolocation_value).strip()
        if geolocation_value.startswith("<") and geolocation_value.endswith(">"):
            geolocation_value = geolocation_value[1:-1]

        if is_valid_http_https_url(geolocation_value):
            return "PASSED"

        cid = geolocation_value.removeprefix("cid:")

        for body in message_data.message_body or []:
            if cid in (body.get("Content-ID") or ""):
                if is_valid_pidf_lo(body.get("body", "")):
                    return "PASSED"

        return "FAILED -> Geolocation is not a valid URL and no valid PIDF-LO body found for Content-ID reference"
    except AssertionError as e:
        return str(e)


def _as_host_list(value) -> list:
    """Normalize a single host or an iterable of hosts (FQDN/IP) into a list."""
    if isinstance(value, (list, tuple, set)):
        return [v for v in value if v]
    return [value] if value else []


_SIP_URI_HOST_RE = re.compile(
    r"sips?:(?:[^@;>\s]*@)?(?P<host>\[[^\]]+\]|[^:;>?\s]+)", re.IGNORECASE
)


def _extract_sip_uri_host(contact: str) -> str:
    """
    Extract the host (FQDN, IPv4 or bracketed-stripped IPv6) from a SIP(S) URI
    found in a Contact header value. Handles display names, '<...>' wrapping,
    missing userinfo, URI parameters and ports. Returns '' if no URI is found.
    """
    match = _SIP_URI_HOST_RE.search(contact)
    if not match:
        return ""
    return match.group("host").strip("[]")


def validate_contact_header_field(contact, sip_uri, bcf_fqdn_or_ip):
    """
    Validates that the Contact header field contains the BCF FQDN or IP address.

    Extracts the host part from the SIP URI in the Contact header (the segment
    between '@' and the optional port ':') and compares it against the expected
    BCF FQDN/IP.

    :param contact: Raw value of the Contact header field (e.g. 'sip:bcf@10.0.0.1:5060').
    :param sip_uri: SIP URI associated with the contact (used for presence validation).
    :param bcf_fqdn_or_ip: Expected BCF FQDN or IP address.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert contact, "FAILED -> Data for 'Contact' header field not found."

        assert sip_uri, "FAILED -> No 'SIP URI' header field data found."
        assert (
            bcf_fqdn_or_ip
        ), "FAILED -> No 'BCF FQDN/IP' data found to verify 'Contact' header field."
        contact_fqdn_or_ip = _extract_sip_uri_host(str(contact))
        assert (
            contact_fqdn_or_ip
        ), f"FAILED -> Unable to extract host from 'Contact' header field: '{contact}'"

        expected_hosts = _as_host_list(bcf_fqdn_or_ip)
        assert contact_fqdn_or_ip.lower() in (h.lower() for h in expected_hosts), (
            f"FAILED -> 'Contact' header field doesn't contain valid FQDN.\n"
            f"Expected: {' or '.join(expected_hosts)},\n"
            f"Actual: {contact_fqdn_or_ip}"
        )

        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_sdp_media_message_body(media_data, bcf_fqdn_or_ip):
    """
    Validates that the SDP body anchors media through the BCF.

    Finds the SDP part in the multipart message body, locates the Connection
    Information line ('c='), and verifies that the connection address matches
    the expected BCF FQDN or IP address.

    :param media_data: List of body part dicts (each with 'Content-Type' and 'body' keys)
                       as returned by extract_all_contents_from_message_body().
    :param bcf_fqdn_or_ip: Expected BCF FQDN or IP address that must appear in 'c=' line.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert media_data, "FAILED -> SDP media message data field not found."
        assert (
            bcf_fqdn_or_ip
        ), "FAILED -> No 'BCF FQDN/IP' data found to verify 'SDP media' header field."
        sdp_parts = [p for p in media_data if "sdp" in p.get("Content-Type", "")]
        assert sdp_parts, "FAILED -> No SDP body part found in media data."

        for sdp in sdp_parts:
            lines = sdp.get("body", "").splitlines()
            assert len(lines) > 2, "FAILED -> Invalid SDP body data."

            c_lines = [line for line in lines if line.startswith("c=")]
            assert (
                c_lines
            ), "FAILED -> No 'c=' (Connection Information) line found in SDP body."

            for line in c_lines:
                parts = line.split()
                assert (
                    len(parts) == 3
                ), f"FAILED -> Malformed SDP Connection Information: '{line}'"
                connection_address = parts[2]
                assert connection_address in _as_host_list(bcf_fqdn_or_ip), (
                    f"FAILED -> SDP media address should be FQDN/IP of BCF."
                    f"\nExpected: {' or '.join(_as_host_list(bcf_fqdn_or_ip))},"
                    f"\nActual: {connection_address}"
                )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_device_fqdn_in_policy_request(fqdn, expected_fqdn, device_descr):
    """
    Validates that the FQDN extracted from a Policy Store GET request's
    'policyQueueName' parameter is a valid FQDN and matches the expected device.

    :param fqdn: FQDN extracted from the Policy Store request URI.
    :param expected_fqdn: Expected FQDN/IP of the device (e.g. ESRP or CHFE).
    :param device_descr: Description of the device, used in error messages.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert (
            fqdn
        ), f"FAILED -> No FQDN found in Policy Store request URI for {device_descr}"
        assert is_valid_fqdn(fqdn), f"FAILED -> '{fqdn}' is not a valid FQDN"
        if expected_fqdn:
            assert fqdn == expected_fqdn, (
                f"FAILED -> Policy Store request URI FQDN for {device_descr} "
                f"does not match.\nExpected: {expected_fqdn},\nActual: {fqdn}"
            )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_policy_queue_name_requested(
    queue_name, policy_type, expected_policy_queue_name, iut_fqdn
):
    """
    Validates that the 'policyQueueName' requested in the Policy Store GET
    request URI matches the expected value for the given policy type.

    :param queue_name: Queue name extracted from the request URI.
    :param policy_type: Policy type being requested (e.g. OriginationRoutePolicy).
    :param expected_policy_queue_name: Expected queue name (e.g. 'queue1', 'chfe').
    :param iut_fqdn: FQDN of the device the queue belongs to (ESRP or CHFE).
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert queue_name, (
            f"FAILED -> No 'policyQueueName' value found in ESRP's "
            f"{policy_type} request to Policy Store"
        )
        expected = f"policyQueueName={expected_policy_queue_name}@{iut_fqdn}"
        actual = f"policyQueueName={queue_name}@{iut_fqdn}"
        assert actual == expected, (
            f"FAILED -> 'policyQueueName' in ESRP's {policy_type} request "
            f"does not match.\nExpected: {expected},\nActual: {actual}"
        )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_xml_body(xml_body, message_descr=None):
    """
    Validates that a given XML body string is well-formed.

    :param xml_body: XML body string to validate.
    :param message_descr: Optional human-readable description of the message,
                          used in the failure message.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    descr = f"{message_descr} " if message_descr else ""
    try:
        assert xml_body, f"FAILED -> No XML body found in {descr}message"
        assert is_valid_xml(xml_body), f"FAILED -> {descr}XML body is malformed"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_held_location_request_xml(xml_body):
    """
    Validates that a HELD 'locationRequest' XML body is well-formed and
    contains the expected HELD namespace/element.

    :param xml_body: XML body string extracted from the HELD POST request.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert xml_body, "FAILED -> No XML body found in HELD locationRequest"
        assert is_valid_xml(xml_body), "FAILED -> locationRequest XML body is malformed"
        assert (
            "urn:ietf:params:xml:ns:geopriv:held" in xml_body
        ), "FAILED -> locationRequest XML missing HELD namespace"
        assert (
            "<locationRequest" in xml_body
        ), "FAILED -> '<locationRequest>' element not found"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_held_location_response_xml(xml_body):
    """
    Validates that a HELD 'locationResponse' XML body is well-formed and
    contains the expected HELD element.

    :param xml_body: XML body string extracted from the HELD 200 OK response.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert xml_body, "FAILED -> No XML body found in HELD locationResponse"
        assert is_valid_xml(
            xml_body
        ), "FAILED -> locationResponse XML body is malformed"
        assert (
            "<locationResponse" in xml_body
        ), "FAILED -> '<locationResponse>' element not found"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def _normalize_uri(uri: str) -> str:
    """Lower-case a URI and drop its scheme and trailing slash for comparison."""
    uri = uri.strip().lower()
    for scheme in ("https://", "http://"):
        uri = uri.removeprefix(scheme)
    return uri.rstrip("/")


def _geolocation_matches_request(geo_value: str, request_uri: str) -> bool:
    """
    True if a single Geolocation value is referenced by the HELD request URI.

    URL values must be equal to the request URI (ignoring scheme, case and a
    trailing slash) or the request URI must extend the value by a path/query
    suffix on a segment boundary. The reverse (request URI being a shorter
    prefix of the value) is not accepted, so a bare host in the request cannot
    match a more specific Geolocation URL. CID values are matched as a whole
    token of the request URI, not as an arbitrary substring.
    """
    if geo_value.lower().startswith("cid:"):
        cid = geo_value[4:].strip()
        if not cid:
            return False
        token = rf"(?<![\w.@-]){re.escape(cid)}(?![\w.@-])"
        return re.search(token, request_uri, re.IGNORECASE) is not None

    geo, req = _normalize_uri(geo_value), _normalize_uri(request_uri)
    if not geo or not req:
        return False
    return req == geo or (req.startswith(geo) and req[len(geo)] in "/?#")


def validate_chfe_contains_osp_geolocation(chfe_to_lis_request, geolocation):
    """
    Validates that CHFE's HELD locationRequest to LIS was built from the
    Geolocation/device URI information that originated from the OSP
    (carried end-to-end in the SIP INVITE's Geolocation header).

    :param chfe_to_lis_request: HTTP packet for CHFE's request to LIS.
    :param geolocation: Geolocation header value from the SIP INVITE received by CHFE.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert (
            geolocation
        ), "NOT RUN -> No Geolocation header found in the INVITE received by CHFE"
        assert (
            chfe_to_lis_request
        ), "FAILED -> No HELD locationRequest from CHFE to LIS found"
        request_uri = str(
            getattr(chfe_to_lis_request.http, "request_full_uri", None)
            or getattr(chfe_to_lis_request.http, "request_uri", None)
            or ""
        )
        assert (
            request_uri
        ), "FAILED -> No request URI found in CHFE's locationRequest to LIS"

        # Geolocation may carry several comma-separated '<...>' values.
        geo_values = [
            v.strip().strip("<>").strip()
            for v in str(geolocation).split(",")
            if v.strip().strip("<>").strip()
        ]
        assert (
            geo_values
        ), "NOT RUN -> No Geolocation value found in the INVITE received by CHFE"

        matched = any(_geolocation_matches_request(v, request_uri) for v in geo_values)
        assert matched, (
            "FAILED -> CHFE's locationRequest does not reference the "
            "Geolocation/device URI information carried from the OSP"
        )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_route_action_in_policy_response(policy_store_data):
    """
    Validates that the NormalNextHopRoutePolicy rule set returned by the
    Policy Store contains a RouteAction, which the ESRP uses to determine
    the SIP URI it forwards the call to (RQ_INTEROP_94 / RQ_INTEROP_95).

    :param policy_store_data: Parsed JSON body of the Policy Store 200 OK
        response to the NormalNextHopRoutePolicy request.
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    try:
        assert isinstance(
            policy_store_data, (dict, list)
        ), "FAILED -> Invalid JSON response from Policy Store"

        policy_array = (
            policy_store_data.get("PolicyArray", policy_store_data)
            if isinstance(policy_store_data, dict)
            else policy_store_data
        )
        policy_elements = (
            policy_array if isinstance(policy_array, list) else [policy_array]
        )
        policies = []
        for policy_element in policy_elements:
            if not isinstance(policy_element, dict):
                continue
            element_policies = policy_element.get("policies") or []
            if isinstance(element_policies, list):
                policies.extend(element_policies)
        assert policies, "FAILED -> No policies found in PolicyArray"

        for policy in policies:
            try:
                policy_json = get_json(policy)
                payload = (
                    decode_base64url(policy_json.get("payload"))
                    if isinstance(policy_json, dict)
                    else None
                )
            except (TypeError, ValueError, AttributeError):
                continue
            if payload and "routeaction" in payload.lower():
                return "PASSED"

        return "FAILED -> No RouteAction found in NormalNextHopRoutePolicy rule set"
    except AssertionError as e:
        return str(e)


def test_policy_array_elements_are_valid(policy_store_data: dict) -> str:
    """
    Validates the 'PolicyArray' format of a policyStore response body.

    :param policy_store_data: Parsed JSON policyStore response body
    :return: "PASSED" or a "FAILED -> ..." error string.
    """
    if not validate_policy_array_elements(policy_store_data):
        return "FAILED -> Invalid 'PolicyArray' content"
    return "PASSED"


def validate_non_sdp_bodies_preserved(
    stimulus_message_body_list, output_message_body_list
):
    """
    Validates that every non-SDP body of the stimulus message is kept in the
    output message (SDP is rewritten by the BCF to anchor media).
    Passes vacuously when the stimulus carries no non-SDP bodies.
    """
    if not stimulus_message_body_list:
        return "FAILED -> No stimulus message found"
    non_sdp = [
        b
        for b in stimulus_message_body_list
        if "sdp" not in (b.get("Content-Type") or "").lower()
    ]
    if not non_sdp:
        return "PASSED"
    missing = [b for b in non_sdp if b not in (output_message_body_list or [])]
    if missing:
        return "FAILED -> outgoing message does not contain all non-SDP bodies from the original"
    return "PASSED"
