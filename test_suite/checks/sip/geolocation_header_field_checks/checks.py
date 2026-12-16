from services.aux_services.sip_msg_body_services import get_message_bodies_matching_cid
from checks.check_decorator import register_check
from services.aux_services.aux_services import is_valid_http_https_url
from services.aux_services.sip_msg_body_services import is_valid_pidf_lo


def test_adding_geolocation_header_pointing_to_pidf_lo(
    stimulus_geolocation_header_cid_list: list,
    output_geolocation_header_cid_list: list,
    output_pidf_lo_body_list: list,
):
    """
    Test to validate if geolocation header field is added to output message
    and contains CID to added PIDF-LO body
    :param stimulus_geolocation_header_cid_list: List of CID values from stimulus message Geolocation header fields
    :param output_geolocation_header_cid_list:  List of CID values from output message Geolocation header fields
    :param output_pidf_lo_body_list: List of message bodies (extracted by
    extract_header_field_value_from_raw_string_body) which are correct PIDF-LO
    """
    try:
        added_geolocation_cid_list = [
            cid
            for cid in output_geolocation_header_cid_list
            if cid not in stimulus_geolocation_header_cid_list
        ]
        assert (
            added_geolocation_cid_list
        ), "FAILED -> added Geolocation header fields not found in output SIP message"
        assert [
            cid
            for cid in added_geolocation_cid_list
            if get_message_bodies_matching_cid(output_pidf_lo_body_list, cid) != []
        ], "FAILED -> added Geolocation header fields CID do not point to PIDF-LO body"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_geolocation_is_valid(message_data) -> str:
    """
    Validate that the Geolocation header references
    an HTTP/HTTPS URL or a valid PIDF-LO body.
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

        return (
            "FAILED -> Geolocation is not a valid URL "
            "and no valid PIDF-LO body found for Content-ID reference"
        )

    except AssertionError as e:
        return str(e)


register_check("test_geolocation_is_valid")(test_geolocation_is_valid)
