import ipaddress
import re
import os
import subprocess
from collections import defaultdict
from typing import Any, List, Optional
from urllib.parse import urlparse
from datetime import datetime

from checks.sip.call_info_header_field_checks.constants import FQDN_PATTERN
from enums import PacketTypeEnum
from services.config.schemas.requirements_schema import REQUIREMENTS_SCHEMA
from services.pcap_service import PcapCaptureService, FilterConfig
from services.aux_services.json_services import get_json, decode_base64url
from services.aux_services.xml_services import extract_all_xml_bodies_from_message
from services.messages.http.http_message import HttpMessage
from services.stub_server.enums import StubServerRole


def extract_header_value_by_separator(
    header: str, separator: str, field_index: int
) -> str | None:
    """
    Extract a specific value from a header line based on the separator and field index.
    """
    try:
        parts = header.split(separator)
        return parts[field_index].strip() if len(parts) > field_index else ""
    except IndexError:
        return None


def extract_header_by_pattern(call_info_header: str, pattern: str) -> str | None:
    """
    Extract a specific emergency call id header based on the Call Info header
    :param call_info_header: Call Info header string
    :param pattern: pattern to match in the Call Info header
    :return: str or None
    """
    try:
        for part in call_info_header.split(","):
            for sub_part in part.split(";"):
                value = sub_part.strip("<>")
                if pattern in value:
                    return value
        return None
    except AttributeError:
        return None


def split_sip_header_by_pattern(header: str):
    # Regex pattern to split on headers like "Header-Name:"
    pattern = r"\b([A-Z][A-Za-z\-]*):"
    matches = list(re.finditer(pattern, header))

    # Extract headers using match positions
    headers = defaultdict(list)
    for i in range(len(matches)):
        key = matches[i].group(1)
        start = matches[i].end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(header)
        value = header[start:end].strip()
        headers[key].append(value)

    # Merge multiple values into comma-separated string
    final_headers = {key: ", ".join(values) for key, values in headers.items()}
    return final_headers


def conduct_test_on_parameter(test_name: str, test_function, test_parameter) -> list:
    return [test_function(test_parameter), test_name]


def conduct_test_on_parameters(
    test_name: str, test_function, test_parameters: list
) -> list:
    return [test_function(*test_parameters), test_name]


def get_general_verdict(intermediate_verdicts) -> str:
    for _verdict in intermediate_verdicts:
        if "FAILED" in str(_verdict[0]):
            return "FAILED"
    return "PASSED"


def get_messages(pcap: PcapCaptureService, message_filter: FilterConfig):
    try:
        return pcap.get_messages_by_config(message_filter)
    except IndexError:
        return None


def get_first_message_matching_filter(
    pcap: PcapCaptureService, message_filter: FilterConfig
):
    try:
        return pcap.get_messages_by_config(message_filter)[0]
    except IndexError:
        return None


def get_http_response_containing_string_in_xml_body_for_message_matching_filter(
    pcap: PcapCaptureService, message_filter: FilterConfig, string_in_message: str
):
    """
    Function tries to find HTTP request matching filter and containing
    given string_in_message and returns response message
    :param pcap: Pcap Service object
    :param message_filter: filter configuration for request message
    :param string_in_message: string to be found in request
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
    string_in_message = re.sub(r"\s+", "", string_in_message)

    # Find message with expected string and save its timestamp
    for message in messages:
        for body in extract_all_xml_bodies_from_message(message):
            # Remove whitespace characters
            body = re.sub(r"\s+", "", body)
            if string_in_message in body:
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


def is_valid_http_https_url(url: str) -> bool:
    """
    Function validated if given string is a valid URL with http/https
    :param url: URL as a string
    :return: True/False
    """
    parsed_url = urlparse(url)
    return bool(
        (parsed_url.scheme == "http" or parsed_url.scheme == "https")
        and re.search(FQDN_PATTERN, parsed_url.netloc)
    )


def extract_list_elements(s):
    match = re.search(r"list\.\[(.*)]", s)
    if not match:
        return []

    content = match.group(1)
    result: List[Any] = []
    current = ""
    bracket_depth = 0
    inside_string = False

    for char in content:
        if char in ('"', "'"):
            inside_string = not inside_string
            current += char
        elif char == "[" and not inside_string:
            bracket_depth += 1
            current += char
        elif char == "]" and not inside_string:
            bracket_depth -= 1
            current += char
        elif char == "," and bracket_depth == 0 and not inside_string:
            result.append(current.strip())
            current = ""
        else:
            current += char

    if current.strip():
        result.append(current.strip())
    return result


def get_sudo():
    user = subprocess.run(["whoami"], capture_output=True, text=True, shell=False)
    if user.stdout.strip() == "root":
        return ""
    return "sudo"


def check_value_for_file_var_mode(value: str, get_type: bool = False):
    """
    :return: value, is file, type
    """
    if value is None:
        return None, False
    if isinstance(value, (int, list, dict)):
        if get_type:
            return value, False, type(value).__name__
        return value, False

    value_split = value.split(".")
    if value_split[0] == "file":
        result = value_split[1]
        for item in value_split[2:]:
            result += f".{item}"

        if get_type:
            return result, True, value_split[0]
        return result, True
    elif value_split[0] == "var":
        result = value_split[0]
        for item in value_split[1:]:
            result += f".{item}"
        if get_type:
            return result, False, value_split[0]
        return result, False
    elif value_split[0] == "list":
        if get_type:
            return extract_list_elements(value), False, value_split[0]
        return extract_list_elements(value), False
    else:
        result = value_split[0]
        for item in value_split[1:]:
            result += f".{item}"
        if get_type:
            return result, False, value_split[0]
        return result, False


def validate_ip_port_combo(ip_port: str) -> bool:
    """
    Validates a string containing an IPv4 address and port in the format 'IP:PORT'.
    ip_port (str): A string like '192.168.64.15:5060'.
    returns: bool: True if the IP and port are both valid, False otherwise.
    """
    if not isinstance(ip_port, str) or not ip_port:
        return False

    try:
        ip, port = ip_port.rsplit(":", 1)

        # Validate IPv4
        ipaddress.IPv4Address(ip)

        # Validate port
        port_num = int(port)
        return 1 <= port_num <= 65535

    except (ValueError, ipaddress.AddressValueError):
        return False


def get_test_id_from_req(req: str) -> list[Any]:
    """
    Get test id from REQUIREMENTS_SCHEMA by REQ name
    :param req: str
    :return: test_id as str
    """
    if req in REQUIREMENTS_SCHEMA.keys():
        return [
            REQUIREMENTS_SCHEMA.get(req).get("test_id"),
            REQUIREMENTS_SCHEMA.get(req).get("subtests"),
        ]
    else:
        return []


def get_action_type(entity_roles: list) -> list:
    action_types: List[Any] = []
    if StubServerRole.SENDER.value in entity_roles:
        action_types.append("send")
    if StubServerRole.RECEIVER.value in entity_roles:
        action_types.append("receive")
    if StubServerRole.OTHER.value in entity_roles:
        action_types.append("other")
    return action_types


def get_ss_role_by_action_type(action_type: str) -> str:
    if action_type == "send":
        return StubServerRole.SENDER
    if action_type == "receive":
        return StubServerRole.RECEIVER
    if action_type == "other":
        return StubServerRole.OTHER
    raise ValueError(f"Unknown action type {action_type}")


def delete_temp_sipp_scenarios():
    scenario_dir = os.path.join("services", "stub_server", "sip", "scenarios")

    if os.path.exists(scenario_dir):
        for filename in os.listdir(scenario_dir):
            file_path = os.path.join(scenario_dir, filename)
            try:
                if os.path.isfile(file_path):
                    os.remove(file_path)
                    print(f"Deleted temp scenario: {file_path}")
            except Exception as e:
                print(f"Failed to delete {file_path}: {e}")


def is_valid_timestamp(timestamp_str):
    """
    Validates whether the given string is a valid timestamp in the specified format.
    :param timestamp_str: The timestamp string to validate.
    :return: bool: True if valid, False otherwise.
    """

    if not isinstance(timestamp_str, str):
        return False

    formats_list = [
        "%Y-%m-%dT%H:%M:%S.%f%z",  # ISO 8601 with microseconds + timezone
        "%Y-%m-%dT%H:%M:%S%z",  # ISO 8601 without microseconds + timezone
    ]

    for time_format in formats_list:
        try:
            datetime.strptime(timestamp_str, time_format)
            return True
        except ValueError:
            pass
    return False


def get_dns_list(pcap_service, fqdn):
    """
    Method that find first message that match parameters - DNS, FQDN from filter config in package
    and has attribute "a" which match an IP address
    :param pcap_service: PcapCaptureService instance or list with packets
    :param fqdn: FQDN value from lab_config
    :return: List of IP addresses returned by DNS for FQDN
    """

    if isinstance(pcap_service, PcapCaptureService):
        packets = pcap_service.capture
    else:
        packets = pcap_service

    for pkt in packets:
        # Use a try-except block to safely access attributes
        try:
            dns_pkt = getattr(pkt, PacketTypeEnum.DNS)
            if dns_pkt.qry_name == fqdn and dns_pkt.a:

                return [
                    re.sub(r"\s+", "", line).split("Address:")[
                        -1
                    ]  # remove space, \t, \r, \n
                    for line in str(dns_pkt).split("\n")  # iterate over raw dns message
                    if "Address: " in line
                ]  # choose only messages that contains "Address: "
        except AttributeError:
            # This handles cases where the packet doesn't have the DNS attribute
            continue
    return []


def get_dns_packets_from_pcap(pcap_service: PcapCaptureService):
    return [
        pkt for pkt in pcap_service.capture if getattr(pkt, PacketTypeEnum.DNS, None)
    ]


def detect_certificate_or_key_alg(
    key_file: str, password: str = None, rsa_default: str = "RS256"
):
    """
    Detects the JWS/JWA 'alg' for a private key OR a certificate (public key) PEM file.
    - EdDSA (Ed25519/Ed448): fully deterministic, always correct.
    - EC (P-256/P-384/P-521/secp256k1): fully deterministic based on curve.
    - X25519/X448: key-agreement keys, not for signing -> returns 'ECDH-ES'.
    - RSA: NOT derivable from the key -> returns rsa_default.
    - DSA: legacy, not part of JOSE/JWA at all -> returns None.
    - Anything else / any error: returns None.
    """
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
        from cryptography.hazmat.primitives.asymmetric.ed448 import (
            Ed448PrivateKey,
            Ed448PublicKey,
        )
        from cryptography.hazmat.primitives.asymmetric.x25519 import (
            X25519PrivateKey,
            X25519PublicKey,
        )
        from cryptography.hazmat.primitives.asymmetric.x448 import (
            X448PrivateKey,
            X448PublicKey,
        )
        from cryptography.hazmat.primitives.asymmetric.rsa import (
            RSAPrivateKey,
            RSAPublicKey,
        )
        from cryptography.hazmat.primitives.asymmetric.dsa import (
            DSAPrivateKey,
            DSAPublicKey,
        )
        from cryptography.hazmat.primitives.asymmetric.ec import (
            EllipticCurvePrivateKey,
            EllipticCurvePublicKey,
            SECP256R1,
            SECP384R1,
            SECP521R1,
            SECP256K1,
        )

        EC_CURVE_TO_ALG = {
            SECP256R1.name: "ES256",
            SECP384R1.name: "ES384",
            SECP521R1.name: "ES512",
            SECP256K1.name: "ES256K",
        }

        with open(key_file, "rb") as f:
            key_data = f.read()

        if not key_data:
            return None

        password_bytes = password.encode("utf-8") if password else None

        key = None

        # --- Try as a private key first ---
        try:
            key = serialization.load_pem_private_key(key_data, password=password_bytes)
        except (ValueError, TypeError):
            pass

        # --- Try as a public key ---
        if key is None:
            try:
                key = serialization.load_pem_public_key(key_data)
            except (ValueError, TypeError):
                pass

        # --- Try as an X.509 certificate (extract its public key) ---
        if key is None:
            try:
                cert = x509.load_pem_x509_certificate(key_data)
                key = cert.public_key()
            except ValueError:
                pass

        if key is None:
            return None  # not a recognizable key/cert format at all

        # --- Signing algorithms ---
        if isinstance(
            key, (Ed25519PrivateKey, Ed25519PublicKey, Ed448PrivateKey, Ed448PublicKey)
        ):
            return "EdDSA"

        if isinstance(key, (EllipticCurvePrivateKey, EllipticCurvePublicKey)):
            return EC_CURVE_TO_ALG.get(key.curve.name)

        if isinstance(key, (RSAPrivateKey, RSAPublicKey)):
            return rsa_default

        # --- Key-agreement algorithms (not signing) ---
        if isinstance(
            key, (X25519PrivateKey, X25519PublicKey, X448PrivateKey, X448PublicKey)
        ):
            return "ECDH-ES"

        # --- Legacy / unsupported by JOSE ---
        if isinstance(key, (DSAPrivateKey, DSAPublicKey)):
            return None

        return None

    except Exception:
        return None


# LogEvent services
def is_valid_route_cause(cause: str) -> bool:
    # NENA STA-010.3f Section 10.20 "Route Cause" Registry — complete "Value" field listing
    route_cause_values = frozenset(
        {
            "Normal-NextHop",  # 200
            "TimeOfDay",  # 401
            "Congestion",  # 402
            "Disaster",  # 403
            "IMR",  # 404
            "GenericPolicy",  # 405
            "Default",  # 406
        }
    )

    route_cause_codes = frozenset({"200", "401", "402", "403", "404", "405", "406"})

    tokens = cause.split()
    return any(t in route_cause_values or t in route_cause_codes for t in tokens)


def get_x5u(message) -> Optional[str]:
    """Returns the 'x5u' value from the JWS Protected Header of the message body, or None."""
    msg = HttpMessage.from_packet(message) if message else None
    jws_object = get_json(msg.body) if msg and msg.body else None
    protected = (
        get_json(decode_base64url(jws_object.get("protected")))
        if isinstance(jws_object, dict)
        else None
    )
    return protected.get("x5u") if protected else None


def get_http_response_code(response) -> Optional[str]:
    """Returns the HTTP status code (e.g. "201", "400") of the response packet, or None."""
    status_code = getattr(getattr(response, "http", None), "response_code", None)
    return str(status_code) if status_code is not None else None
