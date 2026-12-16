_NO_REFER_ERROR = "FAILED -> SIP REFER message from CHFE to ESRP not found"


def _strip_uri_headers(uri: str | None) -> str:
    """Returns the Refer-To URI without the escaped headers (?name=value&...) part."""
    return (uri or "").strip().partition("?")[0]


def validate_refer_to_psap_uri(
    refer_message, refer_to_uri: str | None, expected_uri: str
) -> str:
    """
    Validates that the Refer-To URI is a SIP/SIPS URI equal to the URI of the
    transfer-to PSAP configured on the CHFE (escaped headers are ignored).
    """
    if refer_message is None:
        return _NO_REFER_ERROR

    uri = _strip_uri_headers(refer_to_uri)
    scheme = uri.partition(":")[0].lower()

    if scheme not in ("sip", "sips"):
        return (
            "FAILED -> Refer-To URI must be a SIP/SIPS URI, " f"found: '{refer_to_uri}'"
        )

    # only the scheme and URI parameters may differ from the configured value
    if uri.partition(";")[0].lower() != expected_uri.lower():
        return (
            "FAILED -> Refer-To URI does not match the transfer-to PSAP URI.\n"
            f"***Expected***:\n{expected_uri}\n***Actual***:\n{refer_to_uri}"
        )

    return "PASSED"


def validate_refer_to_entity_number(
    refer_message, refer_to_uri: str | None, expected_number: str
) -> str:
    """
    Validates that the Refer-To URI carries the telephone number of the other
    entity as a tel URI or as a SIP/SIPS URI with the user=phone parameter.
    """
    if refer_message is None:
        return _NO_REFER_ERROR

    uri = _strip_uri_headers(refer_to_uri)
    scheme, _, rest = uri.partition(":")
    scheme = scheme.lower()
    params = [p.lower() for p in rest.split(";")[1:]]

    if scheme == "tel":
        number = rest.partition(";")[0]
    elif scheme in ("sip", "sips"):
        if "user=phone" not in params:
            return (
                "FAILED -> Refer-To SIP URI must contain the user=phone parameter, "
                f"found: '{refer_to_uri}'"
            )
        number = rest.partition("@")[0] if "@" in rest else ""
        number = number.partition(";")[0]
    else:
        return (
            "FAILED -> Refer-To URI must be a tel URI or a SIP/SIPS URI "
            f"with user=phone, found: '{refer_to_uri}'"
        )

    if number != expected_number:
        return (
            "FAILED -> Refer-To telephone number does not match the configured one.\n"
            f"***Expected***:\n{expected_number}\n***Actual***:\n{number}"
        )

    return "PASSED"
