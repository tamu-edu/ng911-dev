import base64
import hashlib
import binascii
import difflib
import logging
import os
import re
import urllib.request
import urllib.error
from urllib.parse import urlparse

# import jwt
import json
from pathlib import Path
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.x509 import load_pem_x509_certificate
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from cryptography.hazmat.backends import default_backend
from typing import Optional, List, Any
from checks.http.checks import is_type
from checks.sip.call_info_header_field_checks.constants import FQDN_PATTERN
from charset_normalizer import from_bytes
from datetime import datetime, timezone

from services.aux_services.sip_msg_body_services import clean_up_string

from jwcrypto import jwk, jws
from jwcrypto.jwk import InvalidJWKValue
from jwcrypto.common import json_encode, JWException, base64url_encode


class EasyJSON:
    """
    Wraps a JSON string or dict of any structure and provides dot-notation access.
    Returns None for any missing or incorrect field.

    Args:
        data (str | dict): A JSON string or a dictionary to wrap.

    How to use:
        data = EasyJSON(data)
        data.service.name = returns service name
        data.service.wrong_key = returns None
    """

    def __init__(self, data: str | dict = None):
        if data is None:
            return

        if isinstance(data, str):
            if not data.strip():
                return
            try:
                data = json.loads(data)
            except json.JSONDecodeError as e:
                print(f"[EasyJSON] JSON parse error: {e}")
                return

        if not isinstance(data, dict):
            print(f"[EasyJSON] Expected str or dict, got {type(data).__name__}")
            return

        for key, value in data.items():
            if isinstance(value, dict):
                setattr(self, key, EasyJSON(value))
            elif isinstance(value, list):
                setattr(
                    self,
                    key,
                    [
                        EasyJSON(item) if isinstance(item, dict) else item
                        for item in value
                    ],
                )
            else:
                setattr(self, key, value)

    def __getattr__(self, key) -> Any:
        return None

    def __bool__(self):
        return bool(self.__dict__)

    def __repr__(self):
        return f"{self.__class__.__name__}({self.__dict__})"


def generate_jws(
    payload_source,
    cert_path: str | None = None,
    key_path: str | None = None,
    key_password: str | None = None,
    output_file: str | None = None,
    cert_url: str | None = None,
    disable_cert_url_checks=False,
    disable_eddsa_checks=False,
    policy_array=False,
    raw_payload=False,
) -> str:
    """
    Generates JSON Web Signatures object:
    - signed using EdDSA with Curve448 (Ed448) algorithm (if cert_path and key_path provided)
        - with header section containing 'x5c' or 'x5u' field
        - 'x5u' contains URL to certificate chain reference. Field added only if 'cert_url' is provided with valid
        reference to certificate chain from 'cert_path'. This param disables adding 'x5c'
        - 'x5c' contains all certificates from chain given in cert_path file. It is added as a list of Base64 encoded
        certs in DER format
        - JWS object is signed with private key which should match first certificate in cert_path given chain
    - unsigned with 'alg': 'none' in header (if cert_path and key_path not provided)
    - XML payload is also supported

    :param payload_source: source of payload. Can be a dict or str containing JSON/XML,
    or str with full path to file containing JSON/XML body
    :param cert_path: optional full path to Ed448 certificate chain file used for signing JWS.
    Certificate corresponding to private key should be first, then optionally subsequent certs used
    for signing can be added
    :param key_path: optional full path to Ed448 private key file for signing
    :param key_password: optional password for the key
    :param output_file: if provided, then signed JWS object string will be saved to the file
    :param cert_url: if provided then 'x5u' param is added to header section with URL to certificate reference
    :param disable_cert_url_checks: if set to True, then method will skip cert_url dereferencing
    and certificate verification
    :param disable_eddsa_checks: if set to True, then method will skip certificate key algorithm verification.
    Used for cases when JWS object need to be signed with incorrect certificate (using worse algorithm than EdDSA)
    :param policy_array: if set to True returns generated JWS in PolicyArray JSON body with 1x element
    :param raw_payload: if set to True, payload_source is used as is, without XML/JSON parsing.
    Used for negative cases: malformed JSON, duplicate keys etc. payload_source must be a str with the payload
    or a full path to a file containing it
    :return: signed JWS object (if output_file not provided)
    """

    def save_file(out_file: str, content: str | dict):
        try:
            dir_name = os.path.dirname(out_file)
            if dir_name:
                os.makedirs(os.path.dirname(out_file), exist_ok=True)
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(content, f, ensure_ascii=False, indent=4)
            print(f"✅ [generate_jws] Saved to: {out_file}")
        except Exception as e:
            print(
                f"❌ [generate_jws] Error occured while saving to file: {out_file}. Error: {e}"
            )

    def read_file(path: str):
        try:
            with open(path, "rb") as f:
                return f.read()
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            UnicodeDecodeError,
            TypeError,
        ):
            print(f"❌ [generate_jws] Could not read file: {path}")
            return b""

    def exit_with_error_msg(msg: str):
        print(f"❌  [generate_jws] {msg}")
        if output_file:
            save_file(output_file, "")
        return ""

    from test_suite.services.aux_services.xml_services import get_xml

    if raw_payload:
        if not isinstance(payload_source, str):
            return exit_with_error_msg(
                "raw_payload requires payload_source as str or path to file. Returning None"
            )
        payload = payload_source
        if os.path.isfile(payload_source):
            payload = read_file(payload_source).decode("utf-8", errors="replace")
    else:
        payload = get_xml(payload_source)
        if not payload:
            payload_json = get_json(payload_source)
            payload = json.dumps(payload_json) if payload_json else None
    if not payload:
        return exit_with_error_msg("Error while loading payload. Returning None")
    header = {}

    if cert_path and key_path:
        from test_suite.services.aux_services.aux_services import (
            detect_certificate_or_key_alg,
        )

        header["alg"] = detect_certificate_or_key_alg(key_path)

        key_file_content = read_file(key_path)

        try:
            if key_password:
                private_key = jwk.JWK.from_pem(
                    key_file_content, password=key_password.encode()
                )
            else:
                private_key = jwk.JWK.from_pem(key_file_content)
        except Exception as e:
            return exit_with_error_msg(
                f"Unexpected error loading the private key from file {key_path}: '{e}'"
                f" Returning None"
            )

        cert_data = read_file(cert_path)

        if key_file_content == b"" or cert_data == b"":
            return exit_with_error_msg(
                f"Error while loading {cert_path} and/or {key_path}. Returning None"
            )

        if not disable_eddsa_checks:
            key_dict = private_key.export(as_dict=True)
            is_eddsa = key_dict.get("kty") == "OKP" and key_dict.get("crv") in (
                "Ed25519",
                "Ed448",
            )
            if not is_eddsa:
                return exit_with_error_msg(
                    f"Private key {key_path} does not use ECDSA with Curve448 (EdDSA) or better. "
                    f"Returning None"
                )

        # Load all certificates from file
        certificates: List[Any] = []
        for cert in cert_data.split(b"-----END CERTIFICATE-----"):
            cert = cert.strip()
            if cert:
                cert = cert + b"\n-----END CERTIFICATE-----"
                cert_loaded = load_pem_x509_certificate(cert, default_backend())
                if not disable_eddsa_checks:
                    if (
                        cert_loaded.signature_algorithm_oid
                        != x509.SignatureAlgorithmOID.ED448
                    ):
                        return exit_with_error_msg(
                            f"Certificate {cert_path} does not use ECDSA with Curve448 (EdDSA) or better. "
                            f"Returning None"
                        )
                certificates.append(cert_loaded)
        # Verify first cert matching private key
        key_public_jwk = jwk.JWK.from_json(private_key.export_public())
        cert_public_pem = (
            certificates[0]
            .public_key()
            .public_bytes(
                encoding=Encoding.PEM, format=PublicFormat.SubjectPublicKeyInfo
            )
        )
        cert_public_jwk = jwk.JWK.from_pem(cert_public_pem)
        if key_public_jwk.thumbprint() != cert_public_jwk.thumbprint():
            return exit_with_error_msg(
                f"Private key {key_path} does not match following certificate from file {cert_path}:"
                f"\n{certificates[0]}"
                f"\nReturning None."
            )

        # If cert_url is provided then verify and add as x5u header field
        if cert_url:
            if "https://" not in cert_url and not disable_cert_url_checks:
                return exit_with_error_msg(
                    "Error while generating JWS - provided cert_url does not use TLS! Returning None"
                )
            if not cert_url.startswith("https://") and not disable_cert_url_checks:
                return exit_with_error_msg(
                    "Error while generating JWS - provided cert_url does not use TLS! Returning None"
                )

            try:
                parsed = urlparse(cert_url)

                if parsed.scheme not in ("http", "https"):
                    return exit_with_error_msg(
                        f"Unsupported URL scheme: {parsed.scheme}"
                    )
                # Ignore nosec B310 as we checked the scheme manually and it is required for logic
                cert_url_data = urllib.request.urlopen(
                    cert_url, timeout=5
                ).read()  # nosec B310
            except Exception:
                if not disable_cert_url_checks:
                    return exit_with_error_msg(
                        f"Error while generating JWS - certificate dereferencing from given url {cert_url} has failed! "
                        f"Returning None"
                    )
                else:
                    cert_url_data = b""
            if cert_url_data not in cert_data and not disable_cert_url_checks:
                return exit_with_error_msg(
                    "Error while generating JWS - certificate provided in cert_url does not match certificate "
                    "provided for signing JWS! Returning None"
                )
            header["x5u"] = cert_url
            header["x5t#S256"] = base64url_encode(
                hashlib.sha256(
                    certificates[0].public_bytes(serialization.Encoding.DER)
                ).digest()
            )
        else:
            # Generate list of encoded certs for x5c header field
            x5c: List[Any] = []
            for cert in certificates:
                cert_der = cert.public_bytes(serialization.Encoding.DER)
                cert_base64 = base64.b64encode(cert_der).decode("utf-8")
                x5c.append(cert_base64)
            header["x5c"] = x5c

        output_jws = jws.JWS(payload.encode())
        output_jws.add_signature(
            private_key, alg=header["alg"], protected=json_encode(header)
        )
        output_jws = output_jws.serialize(compact=True)

        try:
            protected, payload, signature = output_jws.split(".")
            result = {
                "protected": protected,
                "payload": payload,
                "signature": signature,
            }
        except ValueError:
            return exit_with_error_msg("Error while generating JWS! Returning None")
    else:
        header["typ"] = "JWT"
        header["alg"] = "none"
        base64url_header = base64url_encode(json.dumps(header))
        base64url_payload = base64url_encode(payload)

        result = {"header": base64url_header, "payload": base64url_payload}

    if policy_array:
        result = {
            "count": 1,
            "totalCount": 1,
            "policies": [
                result,
            ],
        }

    if output_file:
        save_file(output_file, result)

    return json.dumps(result, ensure_ascii=False, indent=4)


def decode_jws(
    jws_source: dict | str, key_path: str | None = None, key_password: str | None = None
) -> list:
    """
    Decodes given signed or unsigned JSON Web Signature object and returns list with:
    - header of JWS
    - JSON payload

    :param jws_source: source of JWS object. Can be given as str, str with full path to file or JSON dict
    :param key_path: optional full path to private key for decoding with signature checking
    :param key_password: optional password for the key
    :return: [dict with JWS headers JSON, dict with decrypted JSON payload],
        or an empty list if the JWS can't be decoded or verified
    """
    from test_suite.services.aux_services.xml_services import get_xml

    def read_file(path: str):
        try:
            with open(path, "rb") as f:
                return f.read()
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            UnicodeDecodeError,
            TypeError,
        ):
            print(f"❌ [decode_jws] Could not read file: {path}")
            return b""

    jws_object = get_json(jws_source)
    if not jws_object:
        return []

    if jws_object.get("protected", "") and jws_object.get("signature", ""):
        key_data = read_file(key_path)
        try:
            if key_password:
                public_key = jwk.JWK.from_pem(key_data, password=key_password.encode())
            else:
                public_key = jwk.JWK.from_pem(key_data)
        except InvalidJWKValue as e:
            print(f"❌ [decode_jws] Invalid key value: {e}")
            return []
        except ValueError as e:
            print(f"❌ [decode_jws] Invalid PEM data: {e}")
            return []
        except TypeError as e:
            print(f"❌ [decode_jws] Invalid input type: {e}")
            return []
        except Exception as e:
            print(f"❌ [decode_jws] Unexpected error loading key: {e}")
            return []

        jws_string = (
            f"{jws_object.get('protected', '')}."
            f"{jws_object.get('payload', '')}."
            f"{jws_object.get('signature', '')}"
        )

        decoded_jws = jws.JWS()
        try:
            decoded_jws.deserialize(jws_string)
            decoded_jws.verify(public_key)
        except JWException as e:
            print(
                f"❌ [decode_jws] Invalid JWS object or signature verification failed: {e}"
            )
            return []

        decoded_payload_raw = decoded_jws.payload.decode("utf-8")
        decoded_payload = get_xml(decoded_payload_raw)

        if not decoded_payload:
            decoded_payload = get_json(decoded_payload_raw)
        if not decoded_payload:
            decoded_payload = decoded_payload_raw

        return [decoded_jws.jose_header, decoded_payload]
    elif (
        jws_object.get("header", "") or jws_object.get("protected", "")
    ) and jws_object.get("payload", ""):
        if not is_unsigned_jws(jws_object):
            print(
                "❌ [decode_jws] Error while decoding unsigned JWS. Could not find 'alg': 'none' in headers"
            )
            return []
        header = jws_object.get("header", "")
        protected = jws_object.get("protected", "")
        alg_info_source = header if header else protected
        decoded_base64 = decode_base64url(jws_object.get("payload", None))

        decoded_payload = get_xml(decoded_base64)
        if not decoded_payload:
            decoded_payload = get_json(decoded_base64)
        return [decode_base64url(alg_info_source), decoded_payload]
    else:
        print("❌ [decode_jws] Error while decoding JWS. Unrecognized JSON body")
        return []


def get_payload_data_from_file(
    file_path: str,
    file_type: str = "",
    key_path: Optional[str] = "",
    cert_path: Optional[str] = "",
) -> str:
    """
    Reads and extracts payload data from a file based on the specified type.

    :param file_path : Path to the file containing the payload data.
    :param file_type : The format of the payload. Can be 'HTTP', 'JSON', or 'PLAIN'. Defaults to an empty string.
    :param key_path : Key used for signing (only applicable for JSON type). Defaults to an empty string.
    :param cert_path : Certificate used for signing (only applicable for JSON type). Defaults to an empty string.
    :return: Extracted payload data.
    raise: ValueError If an invalid type is provided.
    """
    try:
        with open(file_path, "r", encoding="utf-8") as input_file:
            content = input_file.read().strip()  # Strip to remove trailing newlines
    except (FileNotFoundError, PermissionError, OSError, UnicodeDecodeError, TypeError):
        print(f"❌ Error while reading file: {file_path}. Returning ''")
        return ""

    if file_type.upper() == "HTTP":
        parts = content.split("\n\n", maxsplit=1)
        if len(parts) > 1:
            return parts[1]  # Extract payload after headers
        return ""

    elif file_type.upper() == "JSON":
        try:
            json_data = json.loads(content)
            return json.dumps(generate_jws(json_data, cert_path, key_path))
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON format: {e}")

    elif file_type.lower() == "plain":
        return content

    else:
        print(
            "Invalid format. Supported formats: 'HTTP', 'JSON', 'PLAIN'. Returning ''"
        )
        return ""


def is_jws(jws_body: str | dict, check_base64: bool = False) -> bool:
    """
    Validates correct format of JWS string or dict

    :param jws_body: String or dict representation of JWS JSON body
    :param check_base64: If True, additionally validates that 'payload'
        and 'signature' are valid Base64Url-encoded
    :return: Bool result of check
    """
    jws_json = get_json(jws_body)
    if not jws_json:
        return False

    header, protected, payload, signature = (
        jws_json.get(p, None) for p in ("header", "protected", "payload", "signature")
    )
    if protected:
        try:
            decoded = decode_base64url(protected)
            if decoded:
                header = json.loads(decoded)
            else:
                return False
        except TypeError:
            return False
    elif header:
        try:
            header = json.loads(decode_base64url(header))
        except json.JSONDecodeError:
            return False
    try:
        if not header or not payload:
            return False

        if check_base64:
            if not is_valid_base64url(payload):
                return False
            if signature != "" and not is_valid_base64url(signature):
                return False

        return all(
            (
                "alg" in header.keys(),
                header["alg"] in ("EdDSA", "none"),
                len(payload) > 0,
            )
        )
    except TypeError:
        return False


def is_valid_base64url(string: str) -> bool:
    """
    Returns True if s is valid Base64Url (with or without padding).

    Python's base64.urlsafe_b64decode silently ignores characters
    outside the Base64 alphabet instead of rejecting them, so a
    character-set check runs first to catch invalid input (e.g. "***")
    """
    if not isinstance(string, str) or not string:
        return False

    if not re.fullmatch(r"[A-Za-z0-9_-]*", string):
        return False

    try:
        padding = "=" * (-len(string) % 4)
        base64.urlsafe_b64decode(string + padding)
        return True
    except (binascii.Error, ValueError, TypeError):
        return False


def is_unsigned_jws(jws: str | dict) -> bool:
    if isinstance(jws, str):
        jws = get_json(jws)

    if not isinstance(jws, dict):
        return False

    signature = jws.get("signature", "")
    if not isinstance(signature, str) or signature != "":
        return False

    for f in (jws.get("header"), jws.get("protected")):
        if not f:
            continue

        headers_json = None

        if isinstance(f, dict):
            headers_json = f

        elif isinstance(f, str):
            if is_valid_json(f):
                headers_json = get_json(f)
            else:
                decoded = decode_base64url(f)
                if decoded and is_valid_json(decoded):
                    headers_json = get_json(decoded)

        alg = headers_json.get("alg") if isinstance(headers_json, dict) else None
        if isinstance(alg, str) and alg.strip().lower() == "none":
            return True

    return False


def is_valid_rtsp_url(url: str) -> bool:
    """
    Validate the format of an RTSP URL.

    :param url: RTSP URL to validate
    :return: True if the URL is valid, False otherwise
    """
    rtsp_pattern = re.compile(
        r"^rtsp://"
        r"(([^:@]+:[^:@]+)@)?"  # Optional username:password@
        r"([a-zA-Z0-9.-]+)"  # Host (IP or domain)
        r"(:\d+)?"  # Optional port
        r"(/.*)?$"  # Optional path
    )

    return bool(rtsp_pattern.match(url))


def is_valid_iso_datetime(date_string) -> bool:
    """

    Validates datetime iso format.

    :param date_string: String to validate datetime
    :return: True or False
    """
    try:
        datetime.fromisoformat(date_string)
        return True
    except ValueError:
        return False


def is_signed_by_tracable_pca(jws: str, trusted_pca_pem: str) -> bool:
    def validate_cert_chain(
        cert_chain: List[x509.Certificate], trusted_pca_cert: x509.Certificate
    ) -> bool:
        # Certs in x5c: [leaf, intermediate(s)...]
        for i in range(len(cert_chain) - 1):
            if not is_signed_by(cert_chain[i + 1], cert_chain[i]):
                # Cert not signed by issuer in chain
                return False
        # Last cert must be signed by PCA
        return is_signed_by(trusted_pca_cert, cert_chain[-1])

    def load_cert_chain_from_x5c(x5c_list: List[str]) -> List[x509.Certificate]:
        return [
            x509.load_der_x509_certificate(base64.b64decode(cert)) for cert in x5c_list
        ]

    def is_signed_by(
        issuer_cert: x509.Certificate, subject_cert: x509.Certificate
    ) -> bool:
        try:
            pubkey = issuer_cert.public_key()
            pubkey.verify(
                subject_cert.signature,
                subject_cert.tbs_certificate_bytes,
                # Algorithm is inferred in modern APIs (Ed448, RSA, etc.)
            )
            return True
        except InvalidSignature:
            return False
        except Exception:
            return False

    try:
        # Parse JWS parts
        header_b64, payload_b64, signature_b64 = jws.split(".")
        header = json.loads(base64.urlsafe_b64decode(header_b64 + "==").decode())
        x5c = header.get("x5c", [])
        if not x5c:
            # Missing x5c in JWS header
            return False

        cert_chain = load_cert_chain_from_x5c(x5c)
        leaf_cert = cert_chain[0]
        public_key = leaf_cert.public_key()

        # Verify JWS signature
        signed_data = f"{header_b64}.{payload_b64}".encode()
        signature = base64.urlsafe_b64decode(signature_b64 + "==")

        public_key.verify(signature, signed_data)

        # Load trusted PCA
        pca_cert = x509.load_pem_x509_certificate(trusted_pca_pem.encode())

        # Validate the cert chain
        if not validate_cert_chain(cert_chain, pca_cert):
            # Cert chain is NOT traceable to PCA
            return False

        # JWS is valid and cert is traceable to PCA
        return True

    except InvalidSignature:
        # Invalid JWS signature
        return False
    except Exception:
        # JWS verification failed: {e}
        return False


def validate_identifier(element_record, element_name):
    """
    Validates common logic of logger messages.
    :param element_record: String with unique identifier
    :param element_name: String with that identifies name of event
    :return: "FAILED" or "PASSED" result of testing
    """
    if (result := is_type(element_record, element_name, str)) != "PASSED":
        # Test step result FAILED in case of invalid format
        return result

    if f"urn:emergency:uid:{element_name.lower()}:" not in element_record:
        return f"FAILED-> Missing 'urn:emergency:uid:{element_name}:' in '{element_record}'"

    match = re.search(rf"{re.escape(element_name.lower())}:([^:]+):", element_record)
    logid_string = match.group(1)
    if not (10 <= len(set(logid_string)) <= 36):
        return f"FAILED-> '{element_name}' doesn't contain unique string 10 to 36 characters long"

    fqdn = element_record.split(f"{logid_string}:")[1]
    if not re.search(FQDN_PATTERN, fqdn):
        return f"FAILED-> '{element_name}' doesn't contain FQDN of Logging Service"
    return "PASSED"


def get_jws_from_http_media_layer(http_packet):
    """
    Method that extracts JWS from HTTP MEDIA layer
    @param http_packet:
    @return: JWS string representation or None
    """
    jws = ""
    try:
        hex_str = http_packet.media.type.replace(":", "")
        jws = bytes.fromhex(hex_str).decode("utf-8")
    except (AttributeError, ValueError):
        pass
    return jws


def parse_json_objects(body_str):
    """
    Parse JSON objects from body string (single, newline-separated, or concatenated)

    :param body_str: String containing JSON data (single object, newline-separated, or concatenated)
    :return: List of parsed JSON objects
    """
    json_objects: List[Any] = []

    # Try single JSON object first
    try:
        return [json.loads(body_str)]
    except json.JSONDecodeError:
        pass

    # Try newline-separated objects
    for line in body_str.strip().split("\n"):
        if line.strip():
            try:
                json_objects.append(json.loads(line))
            except json.JSONDecodeError:
                pass

    if json_objects:
        return json_objects

    # Try concatenated JSON objects
    idx = 0
    while idx < len(body_str):
        start = body_str.find("{", idx)
        if start == -1:
            break

        # Find matching closing brace
        open_braces = 0
        end = -1
        for i in range(start, len(body_str)):
            if body_str[i] == "{":
                open_braces += 1
            elif body_str[i] == "}":
                open_braces -= 1
                if open_braces == 0:
                    end = i + 1
                    break

        if end > start:
            try:
                json_obj = json.loads(body_str[start:end])
                json_objects.append(json_obj)
            except json.JSONDecodeError:
                pass
            idx = end
        else:
            idx += 1

    return json_objects


def get_json(json_source) -> dict | None:
    """
    Tries to get JSON object from json_source which can be path to file, JSON str, or dict

    :param json_source: source of JSON payload. Can be a dict or str containing JSON,
                        or str with full path to file containing JSON body
    :return: JSON object as a dict or None
    """
    json_payload = None
    if json_source and isinstance(json_source, str):
        is_path = False
        try:
            is_path = Path(json_source).exists()
        except OSError:
            pass
        if is_path:
            try:
                with open(json_source, "r") as json_file:
                    json_payload = json.load(json_file)
            except json.JSONDecodeError:
                print(f"Unable to load JSON from file: {json_source}")
                return {}
        else:
            try:
                json_payload = json.loads(json_source)
                return json_payload
            except json.JSONDecodeError:
                cleaned = re.sub(r"\s+", " ", json_source).strip()
                match = re.search(r"\{.*}", cleaned)
                if match:
                    try:
                        json_payload = json.loads(match.group())
                        return json_payload
                    except json.JSONDecodeError:
                        print(f"Unable to load JSON from cleaned str: {json_source}")
                        return {}
                else:
                    print(f"No JSON found in string: {json_source}")
                    return {}

    elif json_source and isinstance(json_source, dict):
        json_payload = json_source
    else:
        print(
            "Parameter 'json_source' should be a file path (str type), or JSON body (dict type)"
        )
    return json_payload


def decode_base64url(b64_string: str | None = None) -> str | None:
    if not b64_string:
        return None
    padding = "=" * (-len(b64_string) % 4)
    try:
        bytes_decoded = base64.urlsafe_b64decode(b64_string + padding)
        encoding = from_bytes(bytes_decoded).best().encoding
        return bytes_decoded.decode(encoding)
    except Exception:
        print(f"Failed to decode base64url {b64_string}")
        return None


def is_valid_jcard(obj):
    """
    Validates whether the given object conforms to the jCard format as defined in RFC 7095.
    :param obj: Object to be validated
    :return: True if the object is a valid jCard, False otherwise.
    """
    if not isinstance(obj, list):
        return False

    if len(obj) < 2:
        return False

    if obj[0] != "vcard":
        return False

    for prop in obj[1:]:
        if not isinstance(prop, list):
            return False
        if len(prop) < 4:
            return False
    return True


def is_valid_fqdn(fqdn_string: str) -> bool:
    """
    Validates whether the given string has valid FQDN format.
    :param fqdn_string: String object with FQDN data
    :return: True if the object has valid FQDN format else False.
    """
    # Check if input is a string
    if not isinstance(fqdn_string, str):
        return False

    # Check if input is not an IP
    if fqdn_string.replace(".", "").isdigit():
        return False

    # Check total length
    if len(fqdn_string) == 0 or len(fqdn_string) > 253:
        return False

    # Remove trailing dot if present (valid in FQDN)
    if fqdn_string.endswith("."):
        fqdn_string = fqdn_string[:-1]

    # Split into labels (parts between dots)
    labels = fqdn_string.split(".")
    if len(labels) < 2:
        return False

    # Pattern for valid label:
    # - starts and ends with alphanumeric
    # - can contain hyphens in the middle
    # - 1-63 characters long
    label_pattern = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$")

    # Verify each label
    for label in labels:
        if not label:  # Empty label (consecutive dots)
            return False

        if len(label) > 63:  # Label too long
            return False

        if not label_pattern.match(label):
            return False

    return True


def is_timestamp(value) -> bool:
    """
    Check whether the given value can be parsed as an ISO 8601 datetime string.

    This function validates that the input is a string and attempts to parse it
    using datetime.fromisoformat(). It also supports the 'Z' suffix (UTC),
    converting it to '+00:00' before parsing.

    Args:
        value: Input value to validate.

    Returns:
        bool: True if the value is a valid ISO 8601 datetime string,
              False otherwise.
    """
    if not isinstance(value, str):
        return False

    try:
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"

        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


def iso_to_timestamp(iso_string):
    """
    Convert ISO 8601 datetime string to Unix timestamp (float).
    :param: iso_string: String like '2025-11-18T12:58:03.01-05:00'
    :returns: Float representing Unix timestamp (seconds since epoch)
    """

    if not isinstance(iso_string, str):
        return None
    try:
        # Parse the ISO 8601 string to datetime object
        dt = datetime.fromisoformat(iso_string)

        # Convert to Unix timestamp (float)
        timestamp = dt.timestamp()

        return timestamp
    except Exception as e:
        _logger = logging.getLogger("LoggerService")
        _logger.debug(e)
        return None


def float_timestamp_to_iso(timestamp_str):
    """
    Convert pyshark timestamp to ISO 8601 format with timezone.
    :param: timestamp_str: String like '1763582033.366495000'
    :returns: String like '2025-11-18T12:58:03.01-05:00'
    """
    # Convert string to float (Unix timestamp in seconds)
    timestamp_float = float(timestamp_str)

    # Create datetime object in UTC
    dt_utc = datetime.fromtimestamp(timestamp_float, tz=timezone.utc)

    # Format with 2 decimal places for milliseconds
    formatted = dt_utc.strftime("%Y-%m-%dT%H:%M:%S")
    milliseconds = f"{(dt_utc.microsecond / 1000000):.2f}"[1:4]  # Get .XX part

    # UTC timezone is always +00:00
    return f"{formatted}{milliseconds}+00:00"


def is_valid_json(data) -> bool:
    """
    Validates if the given object is well-formed JSON.

    @param: data: Data to validate.
    @return: bool: True if well-formed JSON, False otherwise.
    """
    try:
        json.loads(data)
        return True
    except (json.JSONDecodeError, TypeError):
        return False


def is_empty_json(data: str) -> bool:
    """
    Checks whether a JSON string represents an empty object or array.

    Args:
        data (str): A JSON-encoded string to check.

    Returns:
        bool: True if the JSON is empty ({} or []), False otherwise.
        Returns True also if the string is blank or cannot be parsed.

    """
    if not isinstance(data, str) or not data.strip():
        return True

    try:
        parsed = json.loads(data)
    except json.JSONDecodeError:
        return True

    return not parsed


def get_jws_data(http_message, key_filepath):
    """
    Extracts JWS payload from HTTP message.

    Supports:
        - unsigned JSON JWS (decoded directly)
        - signed JWS (decoded using key file)
        - missing/invalid key scenarios

    Args:
        http_message (Any): HTTP message containing JWS data.
        key_filepath (str | None): Path to key file for signed JWS decoding.

    Returns:
        tuple:
            payload (dict | None): Decoded payload if available.
            key_found (bool): True if key-based decoding succeeded.
    """

    jdata_from_message = None
    from services.aux_services.message_services import extract_json_data_from_http

    if hasattr(http_message, "http"):
        jdata_from_message = extract_json_data_from_http(http_message)

    if not isinstance(jdata_from_message, dict):
        return None, False

    if not jdata_from_message.get("payload"):
        return None, False

    if is_unsigned_jws(jdata_from_message):
        payload = get_json(decode_base64url(jdata_from_message.get("payload")))
        return payload, True

    if not key_filepath:
        print(
            "⚠️ Signed JWS detected but no key was provided to verify the signature. Payload data will not be extracted ⚠️"
        )
        return None, False

    try:
        _, payload = decode_jws(jdata_from_message, key_filepath)
        return payload, True
    except FileExistsError:
        return None, False


def is_x5t_s256(jws_body: str | dict) -> bool:
    """
    Determines whether a JWS (as a JSON string or dict) has an
    'x5t#S256' parameter (SHA-256 X.509 certificate thumbprint) in its
    protected or unsigned header.

    :param jws_body: String or dict representation of JWS JSON body.
    :return: True if 'x5t#S256' is present in the decoded header, False
        otherwise (including if the JWS itself is malformed).
    """
    try:
        jws_json = get_json(jws_body)
    except Exception:
        return False

    if not isinstance(jws_json, dict):
        return False

    header, protected = (jws_json.get(p, None) for p in ("header", "protected"))

    if protected:
        try:
            decoded = decode_base64url(protected)
            if not decoded:
                return False
            header = json.loads(decoded)
        except (TypeError, json.JSONDecodeError):
            return False
    elif header:
        try:
            header = json.loads(decode_base64url(header))
        except (TypeError, json.JSONDecodeError):
            return False
    else:
        return False

    if not isinstance(header, dict):
        return False

    return "x5t#S256" in header


def has_x5u(jws_input: str | dict | None) -> bool:
    """
    Returns True if the JWS protected header contains the 'x5u' field.
    Returns False if jws or protected header is missing/invalid
    """
    jws_data = jws_input
    if isinstance(jws_input, str):
        try:
            jws_data = json.loads(jws_input)
        except (TypeError, json.JSONDecodeError):
            return False

    if not isinstance(jws_data, dict):
        return False

    protected = jws_data.get("protected")
    if not protected or not isinstance(protected, str):
        return False

    try:
        padding = "=" * (-len(protected) % 4)
        header = json.loads(
            base64.urlsafe_b64decode(protected + padding).decode("utf-8")
        )
    except (ValueError, binascii.Error, UnicodeDecodeError, TypeError):
        return False

    return isinstance(header, dict) and "x5u" in header


def compare_sip_message_content(message_a: str, message_b: str) -> str:
    """
    Compare two SIP message strings line by line after normalizing whitespace.

    Applies clean_up_string() to both inputs, splits each into lines, and
    verifies they contain identical content.

    @param message_a: first SIP message string
    @param message_b: second SIP message string
    @return: 'PASSED' if content matches, or a unified diff string if it does not
    """

    def normalize_lines(text: str) -> list[str]:
        lines = clean_up_string(text).splitlines()
        # Normalize intra-line whitespace (collapse multiple spaces/tabs)
        lines = [
            " ".join(line.split())
            for line in lines
            if line.strip() and not line.lower().startswith("max-forwards")
        ]
        return sorted(lines)

    lines_a = normalize_lines(message_a)
    lines_b = normalize_lines(message_b)

    if lines_a == lines_b:
        return "PASSED"

    diff = difflib.unified_diff(
        lines_a,
        lines_b,
        fromfile="message_a",
        tofile="message_b",
        lineterm="",
    )
    return "FAILED - Messages differ:\n" + "\n".join(diff)
