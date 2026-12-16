from services.aux_services.sip_msg_body_services import is_valid_pidf_lo
from checks.check_decorator import register_check


def test_keeping_original_message_bodies(
    stimulus_message_body_list, output_message_body_list
):
    """
    Test to validate if outgoing message contains original message bodies
    :param stimulus_message_body_list: List of message bodies (extracted by extract_all_contents_from_message_body)
    from stimulus SIP message
    :param output_message_body_list: List of message bodies (extracted by extract_all_contents_from_message_body)
    from output SIP message
    """
    try:
        assert stimulus_message_body_list, "FAILED -> No stimulus message found"

        assert output_message_body_list, "FAILED -> No output messages found"

        assert [
            body
            for body in stimulus_message_body_list
            if body in output_message_body_list
        ], "FAILED - outgoing message does not contain all bodies from the original"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_adding_default_pidf_lo(
    stimulus_message_body_list: list, output_message_body_list: list
):
    """
    Test to validate if default pidf_lo body has been added to message
    :param stimulus_message_body_list: list of bodies from stimulus message
    (returned by function extract_all_contents_from_message_body)
    :param output_message_body_list: list of bodies from output message
    (returned by function extract_all_contents_from_message_body)
    """
    try:
        assert stimulus_message_body_list, "FAILED -> No stimulus message found"

        assert output_message_body_list, "FAILED -> No output messages found"

        assert (
            output_message_body_list
        ), "FAILED -> message bodies not found in outgoing message"
        new_message_bodies = [
            body
            for body in output_message_body_list
            if body not in stimulus_message_body_list
        ]
        assert new_message_bodies, "FAILED -> not found added message bodies"
        assert any(
            is_valid_pidf_lo(body["body"]) for body in new_message_bodies
        ), "FAILED -> correct PIDF-LO not found in added message bodies"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_if_xml_body_list_contains_pidf_lo_location(message_xml_body_list: list):
    """
    Test to validate if XML body in message contains correct PIDF-LO location object
    :param message_xml_body_list: XML message bodies as a list of dicts from
    function extract_all_contents_from_message_body
    """
    try:
        assert message_xml_body_list, "FAILED -> No messages have been found"

        assert message_xml_body_list, "FAILED -> failed to find any XML body in message"
        assert any(
            is_valid_pidf_lo(body["body"]) for body in message_xml_body_list
        ), "FAILED -> XML bodies do not contain correct PIDF-LO location object"
        return "PASSED"
    except AssertionError as e:
        return str(e)


register_check("test_keeping_original_message_bodies")(
    test_keeping_original_message_bodies
)


def validate_sdp_media_message_body(
    media_data,
    bcf_fqdn_or_ip,
) -> str:
    """
    Validate that SDP connection addresses correspond
    to one of the accepted BCF FQDN/IP values.

    Accepts either a single host or a collection of hosts.
    """
    try:
        assert media_data, "FAILED -> SDP media message data field not found."

        assert bcf_fqdn_or_ip, (
            "FAILED -> No 'BCF FQDN/IP' data found "
            "to verify 'SDP media' header field."
        )

        expected_hosts = (
            [host for host in bcf_fqdn_or_ip if host]
            if isinstance(bcf_fqdn_or_ip, (list, tuple, set))
            else [bcf_fqdn_or_ip]
        )

        sdp_parts = [
            part for part in media_data if "sdp" in part.get("Content-Type", "")
        ]

        assert sdp_parts, "FAILED -> No SDP body part found in media data."

        for sdp in sdp_parts:
            lines = sdp.get("body", "").splitlines()

            assert len(lines) > 2, "FAILED -> Invalid SDP body data."

            c_lines = [line for line in lines if line.startswith("c=")]

            assert c_lines, (
                "FAILED -> No 'c=' (Connection Information) " "line found in SDP body."
            )

            for line in c_lines:
                parts = line.split()

                assert len(parts) == 3, (
                    f"FAILED -> Malformed SDP " f"Connection Information: '{line}'"
                )

                connection_address = parts[2]

                assert connection_address in expected_hosts, (
                    "FAILED -> SDP media address should be "
                    "FQDN/IP of BCF."
                    f"\nExpected: {' or '.join(expected_hosts)},"
                    f"\nActual: {connection_address}"
                )

        return "PASSED"

    except AssertionError as e:
        return str(e)


register_check("validate_sdp_media_message_body")(validate_sdp_media_message_body)


@register_check("validate_non_sdp_bodies_preserved")
def validate_non_sdp_bodies_preserved(
    stimulus_message_body_list,
    output_message_body_list,
) -> str:
    """
    Validate that all non-SDP stimulus message bodies
    are preserved in the output message.

    SDP modifications are permitted for media anchoring.
    """
    if not stimulus_message_body_list:
        return "FAILED -> No stimulus message found"

    non_sdp = [
        body
        for body in stimulus_message_body_list
        if "sdp" not in (body.get("Content-Type") or "").lower()
    ]

    if not non_sdp:
        return "PASSED"

    missing = [body for body in non_sdp if body not in (output_message_body_list or [])]

    if missing:
        return (
            "FAILED -> outgoing message does not contain "
            "all non-SDP bodies from the original"
        )

    return "PASSED"
