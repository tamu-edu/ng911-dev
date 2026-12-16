import json
import re
from json import JSONDecodeError
from urllib.parse import unquote

from dateutil import parser
from typing import Union, List, Any
from datetime import datetime

from enums.packet_types import PacketTypeEnum, TransportProtocolEnum
from services.aux_services.json_services import (
    decode_jws,
    get_jws_data,
    is_jws,
    is_unsigned_jws,
    decode_base64url,
)
from services.pcap_service import FilterConfig, PcapCaptureService


def get_header_field_value(message, header_name: str) -> str:
    """
    Returns value of header field for HTTP or SIP message type.
    SIP header fields are extracted from raw string as pyShark does not
    support custom ones
    :param message: Full HTTP/SIP message
    :param header_name: Name of header field for extracting value
    :return: header field value
    """
    if hasattr(message, PacketTypeEnum.HTTP):
        return message.http.get(header_name)
    elif hasattr(message, PacketTypeEnum.SIP):
        # Import required function to prevent circular import
        from services.aux_services.sip_message_services import (
            extract_raw_sip_message_string,
        )

        return extract_header_field_value_from_raw_string_body(
            header_name, extract_raw_sip_message_string(message)
        )
    return ""


def get_header_field_values_list(message, header_name: str) -> list:
    """
    Returns value of header field for HTTP or SIP message type.
    SIP header fields are extracted from raw string as pyShark does not
    support custom ones
    :param message: Full HTTP/SIP message
    :param header_name: Name of header field for extracting value
    :return: header field value
    """
    result = list()
    if not header_name:
        return result
    if hasattr(message, PacketTypeEnum.HTTP):
        return message.http.get(header_name)
    elif hasattr(message, PacketTypeEnum.SIP):
        # Import required function to prevent circular import
        from services.aux_services.sip_message_services import (
            extract_raw_sip_message_string,
        )

        raw_msg_body = extract_raw_sip_message_string(message)
        header_name = header_name.replace(":", "")
        for line in raw_msg_body.splitlines():
            if line.lower().startswith(header_name.lower() + ":"):
                result.append(line.split(":", 1)[1].strip())
    return result


def extract_header_field_value_from_raw_string_body(
    header_name: str, raw_message_body_string: str
) -> str:
    """
    Extracts value of header field from raw message
    :param header_name: Name of header field
    :param raw_message_body_string: raw string body
    :return: Value of header field or None
    """
    if not header_name:
        return ""
    header_name = header_name.replace(":", "")
    for line in raw_message_body_string.splitlines():
        if line.lower().startswith(header_name.lower() + ":"):
            return line.split(":", 1)[1].strip()
    return ""


def extract_all_contents_from_message_body(
    message, ignore_content_type: bool = False
) -> list:
    """
    Extracts contents from message body as a list of dict
    :param message: The full SIP/HTTP message
    :param ignore_content_type: If True, processes body even if Content-Type header is missing
    :return: List of dict, or None if not found
    """
    content_list: List[Any] = []
    if hasattr(message, PacketTypeEnum.HTTP) and hasattr(message.http, "file_data"):
        message_body = message.http.file_data
    elif hasattr(message, PacketTypeEnum.SIP) and hasattr(message.sip, "msg_body"):
        message_body = message.sip.msg_body
    else:
        return []
    content_type = get_header_field_value(message, "Content-Type")
    content_id = get_header_field_value(message, "Content-ID")
    hex_data = message_body.replace(":", "")
    byte_data = bytes.fromhex(hex_data)
    message_body = byte_data.decode("ascii", errors="ignore")
    content_dict = {}

    if not content_type and ignore_content_type:
        message_body = "\n".join([line for line in message_body.splitlines() if line])
        content_dict["Content-Type"] = None
        content_dict["Content-ID"] = content_id
        content_dict["body"] = message_body
        content_list.append(content_dict)
        return content_list

    if content_type:
        if "boundary=" in content_type:
            message_boundary = content_type.split("boundary=")[1].split(";")[0]
            message_boundary = "--" + message_boundary
            contents = message_body.split(message_boundary)
        else:
            content_dict["Content-Type"] = content_type.split(";")[0]
            content_dict["Content-ID"] = content_id
            message_body = "\n".join(
                [line for line in message_body.splitlines() if line]
            )
            content_dict["body"] = message_body
            content_list.append(content_dict)
            return content_list

        for content in contents:
            if not content:
                continue
            # Split to parts separated by empty line
            content_parts = re.split(r"(\r?\n){2,}", content.strip())
            # In part containing header fields read Content-Type and Content-ID
            try:
                content_dict["Content-Type"] = (
                    extract_header_field_value_from_raw_string_body(
                        "Content-Type", content_parts[0]
                    )
                )
                content_dict["Content-ID"] = (
                    extract_header_field_value_from_raw_string_body(
                        "Content-ID", content_parts[0]
                    )
                )
                # Assuming that body is separated by empty line from headers part
                content_dict["body"] = content_parts[2]
                content_list.append(content_dict.copy())
            except IndexError:
                continue
    return content_list


def extract_ip_and_port_from_text(text: str) -> str:
    """
    Extracts first IP_ADDRESS:PORT found in given text
    :param text: any string to check for pattern
    :return: IP_ADDRESS:PORT as a string or None if not found
    """
    if not text:
        return ""

    match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})(?::(\d+))?", text)
    if match:
        ip = match.group(1)
        port = int(match.group(2)) if match.group(2) else None
        return f"{ip}:{port}"
    return ""


def extract_sip_uri_from_text(text: str) -> str:
    """
    Extracts first SIP URI (like sip:test@test.com:5060) found in given text
    :param text: any string to check for pattern
    :return: SIP URI as a string or None if not found
    """
    if not text:
        return ""
    sip_uri_pattern = r"\b(?:sip[s]?):([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,6}(:\d+)?(\S*)?)\b"
    sip_uri = re.search(sip_uri_pattern, text)
    if hasattr(sip_uri, "group"):
        return sip_uri.group(0).split(";")[0]
    else:
        return ""


def get_messages(pcap: PcapCaptureService, message_filter: FilterConfig):
    try:
        return pcap.get_messages_by_config(message_filter)
    except IndexError:
        return None


def get_message_and_jws_by_event_type(
    http_post_messages: list,
    log_event_type: str,
    key_filepath: str,
) -> tuple:
    """Find the first HTTP POST message matching a specific JWS log event type.

    Args:
        http_post_messages: List of PyShark HTTP POST packets.
        log_event_type: The logEventType value to search for (e.g. 'LostResponseLogEvent').
        key_filepath: Path to the key file for JWS decoding.

    Returns:
        Tuple of (jws dict, packet) if found, otherwise (None, None).
        JWS dict may represent either a signed or unsigned payload.
    """
    try:
        if not http_post_messages:
            print("No HTTP POST messages provided")
            return None, None

        for message in http_post_messages:
            try:
                if not hasattr(message, "http") or not hasattr(
                    message.http, "file_data"
                ):
                    continue

                jws, _ = get_jws_data(message, key_filepath)

                if not jws:
                    continue

                payload = jws if not is_unsigned_jws(jws) else jws.get("payload", {})

                if payload.get("logEventType") == log_event_type:
                    return jws, message

            except Exception as e:
                print(f"Error processing message: {e}")
                continue

    except Exception as e:
        print(f"Error in get_message_and_jws_by_event_type: {e}")

    return None, None


def get_http_response_containing_string_in_http_body_for_message_matching_filter(
    pcap: PcapCaptureService,
    message_filter: FilterConfig,
    string_in_message=None,
    uri=None,
):
    """
    Function tries to find HTTP request matching filter and containing
    given string_in_message and returns response message
    :param pcap: Pcap Service object
    :param message_filter: filter configuration for request message
    :param string_in_message: string to be found in request
    :param uri: string to be found in request_uri
    :return: first found response to request matching filter
    and containing string_in_message or None
    """
    try:
        messages = pcap.get_messages_by_config(message_filter)
    except IndexError:
        return None
    response_message = None
    response_timestamp = None

    # Remove whitespace characters
    if string_in_message:
        string_in_message = re.sub(r"\s+", "", string_in_message)

    # Find message with expected string and uri and save its timestamp
    for message in messages:
        if (
            uri is not None
            and string_in_message is None
            and uri.lower() not in str(message.http.request_uri).lower()
        ) or (
            uri is not None
            and string_in_message is not None
            and uri.lower() not in str(message.http.request_uri).lower()
        ):
            continue
        elif (uri is None and string_in_message is not None) or (
            uri is not None
            and string_in_message is not None
            and uri.lower() in str(message.http.request_uri).lower()
        ):
            for body in extract_all_contents_from_message_body(message):
                # Remove whitespace characters
                body["body"] = re.sub(r"\s+", "", body["body"])
                if string_in_message not in body["body"]:
                    continue
                else:
                    response_timestamp = float(message.sniff_timestamp)
        elif (
            uri is not None
            and string_in_message is None
            and uri.lower() in str(message.http.request_uri).lower()
        ):
            response_timestamp = float(message.sniff_timestamp)

    if not response_timestamp:
        return None
    messages_after_timestamp = get_messages(
        pcap,
        FilterConfig(
            src_ip=message_filter.dst_ip,
            dst_ip=message_filter.src_ip,
            packet_type=PacketTypeEnum.HTTP,
            after_timestamp=response_timestamp,
        ),
    )
    # Find first message with any response code
    for message in messages_after_timestamp:
        if hasattr(message.http, "response_code"):
            response_message = message
            break
    return response_message


def get_sip_response_by_attribute_and_attr_value(
    pcap: PcapCaptureService,
    message_filter: FilterConfig,
    attribute="",
    attr_value="",
):
    """
    Function tries to find SIP request timestamp matching filter and containing
    given header_field and returns response message
    :param pcap: Pcap Service object
    :param message_filter: filter configuration for request message
    :param attribute: string to be found in request
    :param attr_value: attribute value to be found in request
    :return: first found response timestamp to request matching filter or None
    """
    try:
        messages = pcap.get_messages_by_config(message_filter)
    except IndexError:
        return None
    response = None

    # Find message with expected string and uri and save its timestamp
    for message in messages:

        if message.sip.get(attribute):
            if not attr_value:
                response = message
                break
            else:
                if attr_value in message.sip.get(attribute):
                    response = message
                    break

    return response


def strip_ansi(text):
    """
    Strips ANSI console colour formatting etc. from raw messages strings
    """
    return re.sub(r"\x1B\[[0-?]*[ -/]*[@-~]", "", text) if text else ""


def extract_json_data_from_http(message):
    try:
        http_message_converted = str(message.http.file_data).replace(":", "")
    except AttributeError:
        return None
    extracted = bytes.fromhex(http_message_converted).decode("ascii", errors="ignore")
    try:
        json_formed = json.loads(extracted)
        return json_formed
    except JSONDecodeError:
        return None


def validate_policy_array_elements(policy_store_data: dict) -> bool:
    """
    Validates 'PolicyArray' elements of policyStore response body.
     *'PolicyArray' with 'count', 'totalCount' and 'policies' members
     *'count' has integer value with number of items in 'policies'
     *'totalCount' has integer value
     *'policies' is array with JWS elements.

    :param policy_store_data: Parsed JSON policyStore response body
    :return: True if 'PolicyArray' elements are valid, False otherwise
    """
    if not isinstance(policy_store_data, dict):
        return False

    # Body may be the PolicyArray itself or wrapped in a 'PolicyArray' member
    policy_array = policy_store_data.get("PolicyArray", policy_store_data)
    elements = policy_array if isinstance(policy_array, list) else [policy_array]
    if not elements:
        return False

    for policy_element in elements:
        if not isinstance(policy_element, dict):
            return False

        count = policy_element.get("count")
        total_count = policy_element.get("totalCount")
        policies = policy_element.get("policies")

        # bool is a subclass of int, so exclude it explicitly
        if any(
            not isinstance(value, int) or isinstance(value, bool)
            for value in (count, total_count)
        ):
            return False
        if not isinstance(policies, list) or count != len(policies):
            return False
        if not all(is_jws(policy) for policy in policies):
            return False

    return True


def get_header_field_multiple_values(
    message, header_name: str, coma_separated=True
) -> set:
    """
    Returns list with values of header field for HTTP or SIP message type.
    SIP header fields are extracted from raw string as pyShark does not
    support custom ones
    :param message: Full HTTP/SIP message
    :param header_name: Name of header field for extracting value
    :return: list with header field values
    """
    result: List[Any] = []
    if hasattr(message, PacketTypeEnum.HTTP):
        return message.http.get(header_name)
    elif hasattr(message, PacketTypeEnum.SIP):
        # Import required function to prevent circular import
        from services.aux_services.sip_message_services import (
            extract_raw_sip_message_string,
        )

        message_str = extract_raw_sip_message_string(message)
        msgs_headers_lst = [
            msg_str
            for msg_str in message_str.splitlines()
            if msg_str.startswith(f"{header_name}: ")
        ]
        if msgs_headers_lst:
            for mgs_header in msgs_headers_lst:
                if coma_separated:
                    result = [
                        extract_header_field_value_from_raw_string_body(
                            header_name, item.strip()
                        )
                        for item in mgs_header.split(",")
                    ]
                else:
                    field_value = extract_header_field_value_from_raw_string_body(
                        header_name, mgs_header
                    )
                    if field_value:
                        result.append(field_value)

    return set(result)


def is_valid_catype_schema(catype: int, namespace: str) -> bool:
    """
    Validates if the provided schema string is correct for the given
    Civic Address (CA) type number.

    :param: catype: String/Int representation of 'caType'.
    :param: catype: String representation of 'namespace' to check.
    :return: bool
    """

    # --- Define Schema Constants ---
    # Schema for types 0-39 and 128
    NAMESPACE_PIDF_BASE = "urn:ietf:params:xml:ns:pidf:geopriv10:civicAddr"

    # Schemas for type 40
    NAMESPACE_PIDF_EXT = "urn:ietf:params:xml:ns:pidf:geopriv10:civicAddr:ext"
    NAMESPACE_NENA = "	urn:nena:xml:ns:pidf:nenaCivicAddr"

    # We use a set for efficient lookup for type 40, as it allows for
    # multiple valid schemas ("OR" logic).
    VALID_TYPE_40_SCHEMAS = {NAMESPACE_PIDF_EXT, NAMESPACE_NENA}

    if isinstance(catype, str):
        catype = int(catype)
    # Rule 1: For types 0-39 and 128
    if (0 <= catype <= 39) or (catype == 128):
        return namespace == NAMESPACE_PIDF_BASE

    # Rule 2: For type 40
    elif catype == 40:
        return namespace in VALID_TYPE_40_SCHEMAS

    # Default case: Your prompt was cut off, so we don't have rules
    # for other types (e.g., 41-127, 129+). We will assume they
    # are invalid until more rules are added.
    else:
        return False


def is_equal_or_after(
    timestamp1: Union[str, datetime], timestamp2: Union[str, datetime]
) -> bool:
    """
    Compare two timestamps and return True if timestamp1 is equal to or after timestamp2.

    Handles various timestamp formats automatically, including:
    - ISO 8601 with timezone: '2035-08-21T12:58:03.01-05:00'
    - ISO 8601 without timezone: '2035-08-21T12:58:03'
    - Standard format: '2024-01-15 14:30:00'
    - Unix timestamps: '1705328400'
    - And many other formats

    :param: timestamp1: First timestamp (string or datetime object)
    :param: timestamp2: Second timestamp (string or datetime object)
    :return: bool: True if timestamp1 >= timestamp2, False otherwise
    """
    # Convert strings to datetime objects if needed
    dt1 = _parse_timestamp(timestamp1)
    dt2 = _parse_timestamp(timestamp2)

    # If both have timezone info or both are naive, compare directly
    if (dt1.tzinfo is None) == (dt2.tzinfo is None):
        return dt1 >= dt2

    # If one has timezone and other doesn't, convert naive to UTC
    if dt1.tzinfo is None:
        dt1 = dt1.replace(tzinfo=datetime.now().astimezone().tzinfo)
    if dt2.tzinfo is None:
        dt2 = dt2.replace(tzinfo=datetime.now().astimezone().tzinfo)

    return dt1 >= dt2


def extract_log_event_types(json_objects):
    """
    Extract all logEventType values from JSON objects

    :param json_objects: List of JSON objects to process
    :return: Set of unique log event types found
    """
    types = set()
    for obj in json_objects:
        if isinstance(obj, dict) and obj.get("logEventType"):
            types.add(obj.get("logEventType"))
    return types


def _parse_timestamp(timestamp: Union[str, datetime]) -> datetime or None:
    """
    Parse a timestamp string into a datetime object using multiple strategies.

    :param: timestamp: Timestamp as string or datetime object
    :returns: datetime: Parsed datetime object
    """
    if isinstance(timestamp, datetime):
        return timestamp

    if not isinstance(timestamp, str):
        raise ValueError(f"Expected string or datetime, got {type(timestamp)}")

    # Try dateutil parser (handles most formats automatically)
    try:
        return parser.parse(timestamp)
    except (ValueError, parser.ParserError):
        pass

    # Try as unix timestamp (integer or float)
    try:
        unix_ts = float(timestamp)
        return datetime.fromtimestamp(unix_ts)
    except (ValueError, OSError):
        pass

    except ValueError:
        return ""


def get_logevent_list_by_type(messages, logevent_type, key_filepath, call_id=None):
    """
    Extracts and decodes JWS-signed log event payloads of a specific type from HTTP messages.

    :param messages: Iterable of pcap messages to search through
    :param logevent_type: The logEventType value to filter by
    :param key_filepath: Path to the key file used to decode JWS payloads
    :param call_id: Optional callIdSip value to further filter results
    :return: List of decoded payload dicts matching the given logevent_type (and call_id if provided)
    """
    result_list = []
    if messages:
        for message in messages:
            if hasattr(message, "http") and hasattr(message.http, "file_data"):
                jws_data_from_message = extract_json_data_from_http(message)
                try:
                    payload_header, payload_data = decode_jws(
                        jws_data_from_message, key_filepath
                    )
                except ValueError:
                    _, payload_data = None, None
                if payload_data:
                    l_event_type = payload_data.get("logEventType", None)
                    call_id_sip = payload_data.get("callIdSip", None)
                    if l_event_type == logevent_type:
                        if call_id:
                            if call_id_sip == call_id:
                                result_list.append(payload_data)
                        else:
                            result_list.append(payload_data)
    return result_list


def get_http_messages_by_log_event_type(
    http_post_messages: list,
    log_event_type: str,
    call_id=None,
) -> list:
    """
    Find HTTP POST messages whose JWS payload matches a specific log
    event type, by reading the JWS 'payload' field directly (Base64Url
    decode + JSON parse) without verifying the signature.

    This deliberately bypasses signature/certificate verification (no
    decode_jws, no key_filepath needed) so that messages with a broken
    or unverifiable signature - but still readable payload content -
    are not silently excluded.

    Args:
        http_post_messages: List of PyShark HTTP POST packets.
        log_event_type: The logEventType value to search for (e.g. 'LostResponseLogEvent').
        call_id: The callId value to search for.

    Returns:
        List of the original HTTP message packets whose JWS payload
        (read without signature verification) matches log_event_type
        (and call_id, if provided).
    """
    result_list = []
    if not http_post_messages:
        return result_list

    for message in http_post_messages:
        if not (hasattr(message, "http") and hasattr(message.http, "file_data")):
            continue

        try:
            jws_json = extract_json_data_from_http(message)
            if not isinstance(jws_json, dict):
                continue

            payload_b64 = jws_json.get("payload")
            decoded_text = decode_base64url(payload_b64)
            if not decoded_text:
                continue

            payload_data = json.loads(decoded_text)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            continue

        if not isinstance(payload_data, dict):
            continue

        l_event_type = payload_data.get("logEventType", None)
        call_id_sip = payload_data.get("callIdSip", None)

        if l_event_type != log_event_type:
            continue

        if call_id and call_id_sip != call_id:
            continue

        result_list.append(message)

    return result_list


def find_200_ok(messages, cseq_method: str) -> str | None:
    """Return '200' if any message in *messages* is a 200 OK for the given CSeq method"""
    if not messages:
        return None

    return next(
        (
            msg.sip.get("status_code")
            for msg in messages
            if hasattr(msg.sip, "status_code")
            and hasattr(msg.sip, "cseq_method")
            and msg.sip.get("status_code") == "200"
            and msg.sip.get("cseq_method") == cseq_method
        ),
        None,
    )


def normalize_string_for_comparison(s: str) -> str:
    """Normalize a string for whitespace-insensitive comparison.

    Strips leading/trailing whitespace from each line, removes empty
    lines, and collapses any remaining runs of whitespace into a single
    space.

    :param s: string to normalize
    :return: normalized string, or the original value unchanged if it
             is not a string
    """

    if not isinstance(s, str):
        return s

    lines = [line.strip() for line in s.splitlines()]
    lines = [line for line in lines if line]
    normalized = " ".join(lines)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def extract_embedded_uri_header(
    uri: str, header_name: str
) -> tuple[str | None, dict[str, str | None], list[str]]:
    """
    Extract a header embedded in a SIP URI (the part after '?'), URL-decoded and split into value and params.
    Accepts a bare URI or a full name-addr header value ('"Name" <uri>;param').
    A repeated param (or a repeated header) is not overwritten: the first value is kept
    and the param name is reported as duplicated.
    e.g. ('<sip:a@b?Replaces=call-1%3Bto-tag%3D1%3Bearly-only>;audio', 'Replaces')
        -> ('call-1', {'to-tag': '1', 'early-only': None}, [])
    :param uri: SIP URI or header value string
    :param header_name: URI header name, case-insensitive (e.g. 'Replaces')
    :return: (value, {lowercase param name: param value or None for flag params},
        sorted lowercase names of duplicated params),
        (None, {}, []) if the URI header is absent or arguments are not str
    """
    if not isinstance(uri, str) or not isinstance(header_name, str):
        return None, {}, []

    if "<" in uri:
        uri = uri.partition("<")[2].partition(">")[0]

    _, separator, uri_headers = uri.partition("?")
    if not separator:
        return None, {}, []

    value = None
    params = {}
    param_names = []
    for uri_header in uri_headers.split("&"):
        name, _, raw_value = uri_header.partition("=")
        if name.strip().lower() != header_name.strip().lower():
            continue

        header_value, *raw_params = unquote(raw_value).split(";")
        is_first_header = value is None
        if is_first_header:
            value = header_value.strip()

        for raw_param in raw_params:
            key, has_value, param_value = raw_param.partition("=")
            key = key.strip().lower()
            if not key:
                continue
            param_names.append(key)
            # Value comes from the first header only, the first occurrence of a param wins
            if is_first_header and key not in params:
                params[key] = param_value.strip() if has_value else None

    duplicate_params = sorted(
        {name for name in param_names if param_names.count(name) > 1}
    )
    return value, params, duplicate_params


##### TLS #####


def get_handshake_types(message) -> list[str]:
    """
    Returns all TLS handshake type codes from a packet.

    :param message: pyshark packet
    :return: List of handshake type codes, empty if packet has no TLS handshake
    """
    types = []
    if message is None:
        return types

    for layer in message.get_multiple_layers("tls"):
        field = layer.get_field("handshake_type")
        if field is not None:
            types.extend(f.show for f in field.all_fields if f.show)
    return types


def get_handshake_protocol_type_name(message):
    """
    Returns the TLS handshake protocol type from a packet message.

    :param message: Pcap message with a TLS layer
    :return: Handshake protocol type string (e.g. "Client Hello"), or empty string if not present
    """
    if hasattr(message.tls, "handshake"):
        return message.tls.handshake.split(": ")[-1].strip()
    else:
        return ""


def get_cipher_suite_values_list(message):
    """
    Returns a list of cipher suite display names from a TLS handshake message.

    :param message: Pcap message with a TLS layer containing handshake cipher suite fields
    :return: List of cipher suite name strings, or empty list if none are present
    """
    result = []
    if not hasattr(message.tls, "handshake_ciphersuite"):
        return result
    for ciper_suite in message.tls.handshake_ciphersuite.all_fields:
        result.append(ciper_suite.showname_value)
    return result


##### Geolocation #####


def get_geolocation_from_message(message):
    # Local import to prevent circular import with xml_services
    from services.aux_services.xml_services import extract_location_from_text

    hex_data = None

    if hasattr(message, "http") and hasattr(message.http, "file_data"):
        hex_data = message.http.file_data.replace(":", "")
    elif hasattr(message, "sip") and hasattr(message.sip, "msg_body"):
        hex_data = message.sip.msg_body.replace(":", "")
    if hex_data:
        byte_data = bytes.fromhex(hex_data)
        message_body = byte_data.decode("ascii", errors="ignore")
        return extract_location_from_text(message_body)
    else:
        return None


##### Media #####


def get_bidirectional_media(ip1: str, ip2: str, pcap_service, interfaces_dict) -> list:
    """Gets RTP messages for both directions between two interfaces."""
    return [
        get_messages(
            pcap_service,
            FilterConfig(
                src_ip=interfaces_dict[src]["ip"],
                dst_ip=interfaces_dict[dst]["ip"],
                src_ip_list=interfaces_dict[src].get("ip_list"),
                dst_ip_list=interfaces_dict[dst].get("ip_list"),
                packet_type=[TransportProtocolEnum.RTP, TransportProtocolEnum.UDP],
            ),
        )
        for src, dst in [(ip1, ip2), (ip2, ip1)]
    ]


def get_payload_type_from_media(packet) -> str:
    if hasattr(packet, "rtp"):
        for line in str(packet.rtp).split("\n"):
            if "Payload type:" in line:
                return line[len("Payload type: ") :]
    return ""


##### Transport #####


def is_tcp_packet(packet) -> bool:
    """Return True if the packet uses TCP as its transport protocol."""
    return getattr(packet, "transport_layer", None) == "TCP"


def is_udp_packet(packet) -> bool:
    """Return True if the packet uses UDP as its transport protocol."""
    return getattr(packet, "transport_layer", None) == "UDP"
