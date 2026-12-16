import re

from services.messages.utils import parse_params, split_header_value_list
from tests.CHFE_025.constants import EIDO_MEDIA_TYPE

# Comma-separated list of integer major versions, e.g. "1" or "1,2,3"
_VERSION_LIST_RE = re.compile(r"^\d+(,\d+)*$")
# Bare version token left over when an unquoted list is split at its comma
_BARE_VERSION_RE = re.compile(r"^\d+(\.\d+)*$")


def get_eido_accept_ranges(accept_headers: list[str] | None) -> list[str]:
    """
    Returns every 'Accept' media range of the request which is the EIDO
    media type (case-insensitive), e.g. 'application/emergency.eido+json;version="1,2"'.

    Quote-aware: commas inside the quoted version list do not split a range.

    Args:
        accept_headers: raw values of the HTTP 'Accept' header field(s).
    """
    media_ranges: list[str] = []
    for header in accept_headers or []:
        for media_range in split_header_value_list(header):
            # Unquoted list (version=1,2) is split at the comma: glue the bare
            # number (e.g. "2" or "2.0") back so it is reported as a malformed
            # version parameter.
            if _BARE_VERSION_RE.match(media_range) and media_ranges:
                media_ranges[-1] += f",{media_range}"
            else:
                media_ranges.append(media_range)
    return [
        media_range
        for media_range in media_ranges
        if media_range.split(";", 1)[0].strip().lower() == EIDO_MEDIA_TYPE
    ]


def describe_accept_headers(accept_headers: list[str] | None) -> str:
    """Human-readable form of the raw 'Accept' header value(s) for error messages."""
    if not accept_headers:
        return "no 'Accept' header present"
    return "Accept: " + ", ".join(accept_headers)


def describe_missing_get(eido_uri: str | None, observed_get_uris: list[str]) -> str:
    """Error for the check 'CHFE sent HTTP GET to the EIDO URI'."""
    if not observed_get_uris:
        return (
            "FAILED -> CHFE sent no HTTP GET request to the Policy Store after the "
            f"SIP INVITE (expected GET {eido_uri})"
        )
    seen = ", ".join(observed_get_uris)
    return (
        f"FAILED -> No HTTP GET to EIDO URI '{eido_uri}' found. "
        f"HTTP GET requests sent CHFE -> Policy Store after the INVITE: {seen}"
    )


def describe_missing_eido_range(accept_headers: list[str] | None) -> str:
    """Error for the check 'Accept header contains the EIDO media range'."""
    if not accept_headers:
        return (
            "FAILED -> HTTP GET request has no 'Accept' header "
            f"(expected a '{EIDO_MEDIA_TYPE};version=\"N\"' media range)"
        )
    return (
        f"FAILED -> 'Accept' header has no '{EIDO_MEDIA_TYPE}' media range. "
        f"{describe_accept_headers(accept_headers)}"
    )


def _version_error(value: str) -> str | None:
    """Returns a description of what is wrong with an unquoted version value, or None."""
    if value == "":
        return "'version' parameter is empty"
    items = value.split(",")
    if any(item.strip() == "" for item in items):
        return f"'version' list '{value}' has an empty item"
    bad = [item for item in items if not item.isdigit()]
    if bad:
        return (
            f"'version' contains '{bad[0]}', which is not an integer major version "
            "(minor/patch versions such as '1.0' are not allowed)"
        )
    return None


def validate_eido_accept_version(eido_ranges: list[str]) -> str:
    """
    Validates the 'version' parameter of the EIDO media range in the
    HTTP GET 'Accept' header: it must be a non-empty, comma-separated
    list of integer major versions. A single version is valid
    (version=1 or version="1"); a list with a comma must be quoted
    (version="1,2", not version=1,2).

    Args:
        eido_ranges: EIDO media ranges from get_eido_accept_ranges().

    Returns:
        str: "PASSED" if the version parameter is valid, otherwise a
        "FAILED -> ..." message describing the error.
    """
    expected = 'expected e.g. version="1" or version="1,2"'
    try:
        assert (
            eido_ranges
        ), f"FAILED -> 'Accept' header does not contain '{EIDO_MEDIA_TYPE}' media range"

        for media_range in eido_ranges:
            version = parse_params(media_range).get("version")
            assert (
                version is not None
            ), f"FAILED -> No 'version' parameter in Accept media range: {media_range} ({expected})"

            is_quoted = len(version) >= 2 and version[0] == version[-1] == '"'
            value = version[1:-1] if is_quoted else version
            error = _version_error(value)
            assert error is None, f"FAILED -> {error}: {media_range} ({expected})"
            assert is_quoted or "," not in value, (
                "FAILED -> 'version' parameter list must be enclosed in quotes: "
                f"{media_range} ({expected})"
            )

        return "PASSED"
    except AssertionError as e:
        return str(e)
