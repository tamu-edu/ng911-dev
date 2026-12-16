import re

from checks.check_decorator import register_check
from services.aux_services.aux_services import is_valid_http_https_url
from services.aux_services.message_services import extract_sip_uri_from_text
from services.aux_services.xml_services import (
    is_valid_xml,
    extract_xml_expiration_time_as_timestamp,
    extract_all_values_for_xml_tag_name,
)


def test_if_location_response_contains_correct_location_uri(output_xml: str):
    """
    Test to validate if XML with locationResponse contains correct locationURI URL
    :param output_xml: XML body from HTTP response
    """
    try:
        assert output_xml, "FAILED -> XML body not found"
        assert is_valid_xml(output_xml), "FAILED -> XML body is incorrect"
        assert extract_sip_uri_from_text(
            str(extract_all_values_for_xml_tag_name(output_xml, "locationURI"))
        ) or is_valid_http_https_url(
            extract_all_values_for_xml_tag_name(output_xml, "locationURI")[0]
        ), "FAILED -> locationURI is missing or has incorrect URL"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_location_response_expiration_time(
    output_xml: str, output_message_timestamp: float
):
    """
    Test to validate if XML with locationResponse contains
    expiration time between 30min and 24h
    :param output_xml: XML body from HTTP response
    """
    try:
        assert output_xml, "FAILED -> XML body not found"
        xml_timestamp = float(extract_xml_expiration_time_as_timestamp(output_xml))
        assert xml_timestamp > (
            output_message_timestamp + (30 * 60)
        ), "FAILED -> expiration time of XML message is lower than 30min"
        assert xml_timestamp < (
            output_message_timestamp + (24 * 60 * 60)
        ), "FAILED -> expiration time of XML message is higher than 24h"
        return "PASSED"
    except AssertionError as e:
        return str(e)


@register_check("validate_held_location_request_xml")
def validate_held_location_request_xml(xml_body) -> str:
    """
    Validate the XML body of a HELD locationRequest.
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


@register_check("validate_held_location_response_xml")
def validate_held_location_response_xml(xml_body) -> str:
    """
    Validate the XML body of a HELD locationResponse.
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
    """
    Normalize a URI for HELD Geolocation comparison.
    """
    uri = uri.strip().lower()

    for scheme in ("https://", "http://"):
        uri = uri.removeprefix(scheme)

    return uri.rstrip("/")


def _geolocation_matches_request(
    geo_value: str,
    request_uri: str,
) -> bool:
    """
    Check whether the HELD request URI references
    the given Geolocation value.
    """
    if geo_value.lower().startswith("cid:"):
        cid = geo_value[4:].strip()

        if not cid:
            return False

        token = rf"(?<![\w.@-]){re.escape(cid)}(?![\w.@-])"

        return (
            re.search(
                token,
                request_uri,
                re.IGNORECASE,
            )
            is not None
        )

    geo = _normalize_uri(geo_value)
    req = _normalize_uri(request_uri)

    if not geo or not req:
        return False

    return req == geo or (req.startswith(geo) and req[len(geo)] in "/?#")


@register_check("validate_held_request_geolocation")
def validate_held_request_geolocation(
    request_uri,
    geolocation,
) -> str:
    """
    Validate that a HELD locationRequest URI references
    information carried in the SIP Geolocation header.

    Request existence must be established by the caller.
    """
    try:
        assert geolocation, (
            "NOT RUN -> No Geolocation header found " "in the INVITE received by CHFE"
        )

        assert request_uri, (
            "FAILED -> No request URI found " "in CHFE's locationRequest to LIS"
        )

        geo_values = [
            value.strip().strip("<>").strip()
            for value in str(geolocation).split(",")
            if value.strip().strip("<>").strip()
        ]

        assert geo_values, (
            "NOT RUN -> No Geolocation value found " "in the INVITE received by CHFE"
        )

        matched = any(
            _geolocation_matches_request(value, request_uri) for value in geo_values
        )

        assert matched, (
            "FAILED -> CHFE's locationRequest does not reference the "
            "Geolocation/device URI information carried from the OSP"
        )

        return "PASSED"
    except AssertionError as e:
        return str(e)
