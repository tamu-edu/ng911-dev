import json
import random  # nosec B311
import secrets
import string
from typing import List, Any

import requests
import os
import time
import base64

from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed448, rsa, ed25519
from cryptography.hazmat.backends import default_backend
from datetime import datetime, timedelta
from pathlib import Path
from services.aux_services.json_services import (
    decode_jws,
    is_valid_fqdn,
    get_json,  # noqa: F401
    has_x5u,  # noqa: F401
)
from services.aux_services.message_services import (
    get_http_messages_by_log_event_type,  # noqa: F401
    extract_json_data_from_http,  # noqa: F401
)
from checks.jws.checks import is_valid_algorithm  # noqa: F401
from services.aux_services.json_services import generate_jws as gjws
from services.aux_services.aux_services import validate_ip_port_combo
from test_suite.enums import PacketTypeEnum
from typing import Literal, Optional
from .checks_pre_steps import *  # noqa: F401, F403
from collections.abc import Callable
from services.aux_services.message_services import (
    get_header_field_value,  # noqa: F401, F403
)
from services.aux_services.sip_services import (
    extract_sip_header_values,  # noqa: F401, F403
)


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
    return gjws(
        payload_source=payload_source,
        cert_path=cert_path,
        key_path=key_path,
        key_password=key_password,
        output_file=output_file,
        cert_url=cert_url,
        disable_cert_url_checks=disable_cert_url_checks,
        disable_eddsa_checks=disable_eddsa_checks,
        policy_array=policy_array,
        raw_payload=raw_payload,
    )


def get_logevent_id_list_from_json(
    json_source: str | dict,
    jws_param_name: str,
    key_path: str,
    jws_param_value: str | None = None,
    key_password: str | None = None,
) -> list:
    result: List[Any] = []
    if isinstance(json_source, str):
        with open(json_source, "r") as f:
            data = json.load(f)
    elif isinstance(json_source, dict):
        data = json_source
    else:
        print(f"❌ Param json_source has incorrect type: {type(json_source)}")
        return []
    if "logEventContainers" in data.keys():
        log_event_cont_list = data.get("logEventContainers", [])
        for log_event_container in log_event_cont_list:
            if (
                "logEvent" in log_event_container.keys()
                and "logEventId" in log_event_container.keys()
            ):
                decoded_jws = decode_jws(
                    log_event_container.get("logEvent"), key_path, key_password
                )
                if len(decoded_jws) == 2:
                    try:
                        payload_data = json.loads(decoded_jws[1].strip())
                    except json.JSONDecodeError:
                        print(
                            "⚠️ Error decoding LogEvent JSON object, returning empty dict"
                        )
                        payload_data = {}
                else:
                    payload_data = {}
                if jws_param_name in payload_data.keys():
                    if jws_param_value:
                        if payload_data.get(jws_param_name) == jws_param_value:
                            result.append(log_event_container.get("logEventId"))
                    else:
                        result.append(log_event_container.get("logEventId"))
    return result


def return_first_element_from_list(list_param: list) -> str:
    return str(list_param[0]) if list_param else ""


def send_http_request(
    url: str,
    method: str,
    content_type: str = "application/json",
    cert_path: str | None = None,
    key_path: str | None = None,
    is_https: bool = False,
    body=None,
) -> dict | str | None:
    try:
        session = requests.Session()
        headers = {"Content-Type": content_type}

        # If HTTPS and certificate is provided
        cert = (cert_path, key_path) if is_https and cert_path and key_path else None

        response = session.request(
            method=method.upper(),
            url=url,
            headers=headers,
            data=body.encode() if isinstance(body, str) else body,
            cert=cert,
            verify=False,  # Disable certificate verification (adjust if needed)
        )

        response.raise_for_status()
        try:
            return response.json()
        except json.decoder.JSONDecodeError:
            return response.text

    except requests.RequestException as e:
        print(f"[ERROR] HTTP request failed: {e}")
        return {}


def get_param_string_value_from_json_file(input_json_file: str, param_name: str) -> str:
    try:
        with open(input_json_file, "r") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    value = data.get(param_name)
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def replace_string_in_file(
    input_file: str, param_name: str, value: str | int | None, output_file: str
):
    """
    Replaces all occurrences of `param_name` with `value` in a text file.

    :param input_file: Path to the input file.
    :param param_name: String to be replaced.
    :param value: Replacement string/int.
    :param output_file: Path to save the modified file.
    """
    # if not value:
    #     print(f"⚠️ Empty value for replacing string '{param_name}' in file '{input_file}'. Skipping this step.")
    #     return
    if value is None:
        value = ""
    elif isinstance(value, int):
        value = str(value)
    input_file = input_file.removeprefix("file.")
    output_file = output_file.removeprefix("file.")
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            content = f.read()
    except FileNotFoundError:
        print(f"❌ File not found: {input_file}")
        return
    except Exception as e:
        print(f"❌ Failed to read {input_file}: {e}")
        return

    updated_content = content.replace(param_name, value)

    try:
        directory = os.path.dirname(output_file)
        os.makedirs(directory, exist_ok=True)
        if os.path.exists(output_file):
            os.remove(output_file)
            print(f"⚠️ File exists, removing {output_file}")
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(updated_content)
        print(f"✅ Replaced '{param_name}' with '{value}' and saved to {output_file}")
    except Exception as e:
        print(f"❌ Failed to write to {output_file}: {e}")


# --------------------------------------------------------------------------- #
# Shared helpers (used by both modify_json_file and remove_json_field_from_file)
# --------------------------------------------------------------------------- #


def _find_index(items: list, key: str) -> int:
    """Resolve a list path segment to an index: 'field=value' selector or an integer."""
    if "=" in key:
        field, expected = key.split("=", 1)
        for i, item in enumerate(items):
            if isinstance(item, dict) and str(item.get(field)) == expected:
                return i
        raise KeyError(f"No list item with {field}={expected}")
    return int(key)


def _step(node: Any, key: str) -> Any:
    """Descend one path segment: dict key, list index, or list item selected by 'field=value'."""
    if isinstance(node, list):
        return node[_find_index(node, key)]
    return node[key]


def _transform_json_file(
    input_file: str,
    output_file: str,
    transform: Callable[[Any], Any],
    action: str,
) -> bool:
    """
    Read JSON from `input_file`, pass it to `transform` (which edits it in place or returns
    a new object) and write the result to `output_file`. Prints a message and returns False
    on any failure; `action` (e.g. "set 'a.b'") is used in the "Cannot ..." message.
    """
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"❌ File not found: {input_file}")
        return False
    except (
        OSError,
        ValueError,
    ) as e:  # ValueError covers JSONDecodeError / bad encoding
        print(f"❌ Cannot read '{input_file}': {e}")
        return False

    try:
        result = transform(data)
    except (KeyError, IndexError, ValueError, TypeError) as e:
        print(f"❌ Cannot {action}: {type(e).__name__}: {e}")
        return False

    try:
        if directory := os.path.dirname(output_file):
            os.makedirs(directory, exist_ok=True)
        if os.path.exists(output_file):
            print(f"⚠️ File exists, overwriting {output_file}")
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=4, ensure_ascii=False)
    except (OSError, TypeError) as e:
        print(f"❌ Failed to write output: {e}")
        return False

    print(f"✅ Output saved to: {output_file}")
    return True


# --------------------------------------------------------------------------- #
# Set / append
# --------------------------------------------------------------------------- #


def _as_json_container(value: str | int) -> Any:
    """Turn '{...}' / '[...]' JSON text into a dict/list; anything else stays as-is."""
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return value
        if isinstance(parsed, (dict, list)):
            return parsed
    return value


def _set_nested(data: Any, path: str, value: str | int, sep: str = ".") -> None:
    """Set `value` at `path` inside `data` (in place). See modify_json_file for the path syntax."""
    item = _as_json_container(value)
    segments = path.split(sep)
    *parents, leaf = segments
    node = data
    for i, key in enumerate(parents):
        if isinstance(node, dict) and key not in node:
            # A missing key followed by "-" must become a list so the append has a target.
            node[key] = [] if segments[i + 1] == "-" else {}
        node = _step(node, key)

    if isinstance(node, list):
        if leaf == "-":
            node.append(item)
        else:
            node[int(leaf)] = item
    elif leaf == "-":
        raise TypeError("'-' appends to a list, but the parent is not a list")
    else:
        node[leaf] = item


def modify_json_file(
    json_input_file: str, param_name: str, value: str | int, output_file: str
) -> bool:
    """
    Load a JSON file, set/add/append a value at a (possibly nested) path, and save the
    result to a new file. The input file is never modified.

    Example input JSON used in the examples below:

        {
            "name": "app",
            "server": {"host": "localhost", "port": 8080},
            "users": [
                {"id": "u1", "role": "admin", "tags": ["a", "b"]},
                {"id": "u2", "role": "guest"}
            ]
        }

    Path syntax (`param_name`): segments separated by ".". The LAST segment is the target,
    everything before it is the route to get there.

        segment          meaning
        ---------------  ----------------------------------------------------------
        key              dict key. Missing intermediate keys are created as {}
                         (or as [] when the next segment is "-").
        0, 1, -1 ...     list index (negative counts from the end)
        field=value      list item whose `field` equals `value` (compared as text);
                         first match wins. Safer than an index when order can change.
        -  (last only)   append to the list instead of replacing an item

    Behavior of the last segment:
        - dict parent: sets the key (adds it if absent, overwrites it if present)
        - list parent + index: REPLACES that item
        - list parent + "-": APPENDS ONE item (a JSON array value becomes ONE nested
          item, not several appended items)
          (a JSON array becomes ONE nested item, not several appended items)
        - missing parent + "-": the parent list is created, then the item appended
        - dict parent + "-": error (TypeError), nothing is written

    Examples (applied to the example JSON above, one at a time; only the changed
    part of the result is shown):

        param_name              value                              result
        ----------------------  ---------------------------------  ------------------------
        "name"                  "demo"                             "name": "demo"
        "server.port"           9090                               server.port becomes 9090
        "server.timeout"        30                                 adds server.timeout = 30
        "users.id=u2.role"      "member"                           u2 role becomes "member"
        "users.0.role"          "owner"                            first user role "owner"
        "users.-1.role"         "viewer"                           last user role "viewer"
        "users.id=u1.email"     "a@x.com"                          adds "email" to u1
        "users.id=u1.tags.0"    "z"                                tags: ["z", "b"]
        "users.id=u1.tags.-"    "c"                                tags: ["a", "b", "c"]
        "users.id=u2.tags"      '["x", "y"]'                       sets/replaces u2 "tags"
        "users.-"               '{"id": "u3", "role": "guest"}'    appends user u3

    Notes:
        - `value` is stored as given (str stays str, int stays int), with one exception:
          text that is a valid JSON object or array ('{"a": 1}' / '[1, 2]') is parsed into
          a real dict/list, whether you set a key, replace a list item or append. So a
          string that is itself valid JSON object/array text can't be stored literally.
        - The JSON text must be valid (double quotes): '{"id": "u3"}' works, while
          "{'id': 'u3'}" or '["a": 1]' is stored as a plain string.
        - "field=value" selectors apply to lists only; on a dict "a=b" is a literal key.
        - Keys containing "." can't be addressed (the path is split on every ".").
        - The output file is overwritten if it exists; missing directories are created.

    :param json_input_file: Path to the input JSON file.
    :param param_name: Path to the target, see above.
    :param value: Value to set or append.
    :param output_file: Path where the modified JSON is saved.
    :return: True if the file was written, False if anything failed (a message is printed).
    """

    def apply(data: Any) -> Any:
        _set_nested(data, param_name, value)
        return data

    return _transform_json_file(
        json_input_file, output_file, apply, f"set '{param_name}'"
    )


# --------------------------------------------------------------------------- #
# Remove
# --------------------------------------------------------------------------- #


def _remove_nested(data: Any, path: str, sep: str = ".") -> None:
    """
    Remove the target of `path` from `data` (in place). Same path syntax as
    modify_json_file. The route to the target must exist (else KeyError/IndexError);
    a missing final dict key is a no-op, so removal is idempotent.
    """
    *parents, leaf = path.split(sep)
    node = data
    for key in parents:
        node = _step(node, key)

    if isinstance(node, list):
        del node[_find_index(node, leaf)]
    else:
        node.pop(leaf, None)


def _remove_key_everywhere(obj: Any, name: str) -> Any:
    """Return a copy of `obj` with every dict key called `name` removed, at any depth."""
    if isinstance(obj, dict):
        return {k: _remove_key_everywhere(v, name) for k, v in obj.items() if k != name}
    if isinstance(obj, list):
        return [_remove_key_everywhere(item, name) for item in obj]
    return obj


def remove_json_field_from_file(
    json_input_file: str, param_name: str, output_file: str, remove_all: bool = False
) -> bool:
    """
    Remove a field (or list item) from a JSON file and save the result to a new file.
    The input file is never modified.

    Two modes:

    remove_all=False (default): `param_name` is a PATH, same syntax as modify_json_file.
        A plain name such as "name" removes that top-level key (as before).

    remove_all=True: `param_name` is a plain key name, removed at EVERY depth
        (the path syntax is not used in this mode).

    Example input JSON used in the examples below:

        {
            "name": "app",
            "server": {"host": "localhost", "port": 8080},
            "users": [
                {"id": "u1", "role": "admin", "tags": ["a", "b"]},
                {"id": "u2", "role": "guest"}
            ]
        }

    Path syntax: segments separated by ".", the LAST segment is what gets removed.

        segment          meaning
        ---------------  ----------------------------------------------------------
        key              dict key
        0, 1, -1 ...     list index (negative counts from the end)
        field=value      list item whose `field` equals `value` (first match wins)

    Examples (remove_all=False, applied to the example JSON, one at a time):

        param_name              result
        ----------------------  ------------------------------------------------
        "name"                  removes the top-level "name"
        "server.port"           removes "port" from "server"
        "users.id=u1.role"      removes "role" from user u1 only
        "users.1.role"          removes "role" from the second user (by index)
        "users.id=u1.tags.0"    removes the first tag ("a") from u1's tags
        "users.id=u2"           removes the whole user u2 from the list
        "users.-1"              removes the last user

    Examples (remove_all=True):

        "role"                  removes "role" from every user, at any depth
        "id"                    removes "id" from every user

    Notes:
        - A missing FINAL dict key is not an error: nothing is removed and the file
          is still written. A broken route (unknown parent key, no list item matching
          the selector, index out of range) fails: a message is printed, False returned.
        - "field=value" selectors apply to lists only. Keys containing "." can't be
          addressed in path mode.
        - The output file is overwritten if it exists; missing directories are created.

    :param json_input_file: Path to the input JSON file.
    :param param_name: Path to remove (default mode) or key name (remove_all=True).
    :param output_file: Path to the output JSON file.
    :param remove_all: Remove the key name at every depth instead of a single path.
    :return: True if the file was written, False if anything failed (a message is printed).
    """

    def apply(data: Any) -> Any:
        if remove_all:
            return _remove_key_everywhere(data, param_name)
        _remove_nested(data, param_name)
        return data

    return _transform_json_file(
        json_input_file, output_file, apply, f"remove '{param_name}'"
    )


def extract_from_config(
    config_part: list | dict,
    extract_field: str,
    where_field: str | None = None,
    where_value=None,
):
    if isinstance(config_part, list):
        for item in config_part:
            if isinstance(item, dict) and item.get(where_field) == where_value:
                return item.get(extract_field)
    elif isinstance(config_part, dict):
        return config_part.get(extract_field)
    return None


def generate_str(string_to_modify: str, variables: list) -> str:
    return string_to_modify.format(*variables)


def generate_url(
    address: list | str,
    protocol: str = "http",
    port: str | int = "80",
    url_prefix: str | None = None,
    path: str | None = None,
) -> str:
    if isinstance(address, list) and len(address) > 0:
        address = next((a for a in address if a), None) or ""
    if not address:
        print(
            f"⚠️ Could not find FQDN or IP while generating url for: "
            f"'{protocol}://{address}:{str(port)}/{(path or "").removeprefix('/')}'"
        )
        return ""
    if path:
        if not url_prefix:
            return f"{protocol.removesuffix('://')}://{address}:{str(port)}/{path.removeprefix('/')}"
        else:
            return (
                f"{protocol.removesuffix('://')}://{address}:{str(port)}/"
                f"{url_prefix.removeprefix('/').removesuffix('/')}/"
                f"{path.removeprefix('/')}"
            )
    else:
        if not url_prefix:
            return f"{protocol.removesuffix('://')}://{address}:{str(port)}"
        else:
            return (
                f"{protocol.removesuffix('://')}://{address}:{str(port)}/"
                f"{url_prefix.removeprefix('/').removesuffix('/')}"
            )


def generate_random_certificate(
    output_certificate_file,
    output_key_file,
    common_name="Ex Common Name",
    algorithm="ed448",
):
    if algorithm.lower() == "ecdsa":
        private_key = ec.generate_private_key(ec.SECP256R1(), default_backend())
    elif algorithm.lower() == "ed448":
        private_key = ed448.Ed448PrivateKey.generate()
    elif algorithm.lower() == "rsa":
        private_key = rsa.generate_private_key(
            public_exponent=65537, key_size=2048, backend=default_backend()
        )
    else:
        raise ValueError("Unsupported algorithm. Use 'ecdsa', 'ed448', or 'rsa'.")

    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
            x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "CA"),
            x509.NameAttribute(NameOID.LOCALITY_NAME, "Example City"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Example Org"),
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
        ]
    )

    cert_builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.utcnow() - timedelta(days=1))
        .not_valid_after(datetime.utcnow() + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    )

    # ✨ Conditional signing logic
    if algorithm.lower() == "ecdsa":
        cert = cert_builder.sign(private_key, hashes.SHA512(), default_backend())
    elif algorithm.lower() == "rsa":
        cert = cert_builder.sign(private_key, hashes.SHA256(), default_backend())
    else:
        cert = cert_builder.sign(private_key, algorithm=None, backend=default_backend())

    if os.path.exists(output_certificate_file):
        os.remove(output_certificate_file)
        print(f"⚠️ File exists, removing {output_certificate_file}")

    with open(output_certificate_file, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))

    if os.path.exists(output_key_file):
        os.remove(output_key_file)
        print(f"⚠️ File exists, removing {output_key_file}")

    with open(output_key_file, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )

    print(f"✅ Certificate saved to {output_certificate_file}")
    print(f"🔐 Private key saved to {output_key_file}")


class CertificateGenerationError(RuntimeError):
    """
    Raised when certificate generation fails in strict mode.

    This exception indicates a non-recoverable PKI operation failure,
    such as invalid key type, broken PEM format, incorrect password,
    signing failure, or filesystem write error.

    In TestSuite environments, this exception may be suppressed when
    allow_empty_on_error=True to intentionally generate invalid artifacts.
    """

    pass


SigningAlgorithm = Literal["Ed448", "Ed25519", "RSA2048", "RSA3072", "RSA4096"]

_RSA_KEY_SIZES: dict[str, int] = {
    "RSA2048": 2048,
    "RSA3072": 3072,
    "RSA4096": 4096,
}


def _expected_key_type(algorithm: SigningAlgorithm) -> type:
    if algorithm == "Ed448":
        return ed448.Ed448PrivateKey
    if algorithm == "Ed25519":
        return ed25519.Ed25519PrivateKey
    if algorithm in _RSA_KEY_SIZES:
        return rsa.RSAPrivateKey
    raise ValueError(f"Unsupported algorithm: {algorithm}")


def _generate_leaf_key(algorithm: SigningAlgorithm):
    if algorithm == "Ed448":
        return ed448.Ed448PrivateKey.generate()
    if algorithm == "Ed25519":
        return ed25519.Ed25519PrivateKey.generate()
    if algorithm in _RSA_KEY_SIZES:
        return rsa.generate_private_key(
            public_exponent=65537,
            key_size=_RSA_KEY_SIZES[algorithm],
        )
    raise ValueError(f"Unsupported algorithm: {algorithm}")


def _signing_hash_algorithm(
    algorithm: SigningAlgorithm,
) -> Optional[hashes.HashAlgorithm]:
    if algorithm in ("Ed448", "Ed25519"):
        return None
    if algorithm in _RSA_KEY_SIZES:
        return hashes.SHA256()
    raise ValueError(f"Unsupported algorithm: {algorithm}")


def generate_pca_signed_certificate(
    pca_cert_file: str,
    pca_cert_key: str,
    output_cert_cn: str,
    output_cert_file: str,
    output_key_file: str,
    algorithm: SigningAlgorithm = "Ed448",
    pca_cert_password: Optional[str] = None,
    output_cert_password: Optional[str] = None,
    validity_days: int = 365,
    allow_empty_on_error: bool = True,
) -> None:
    """
    Generate an leaf certificate signed by a PCA (issuer) certificate.

    This function:
        1. Loads a PCA certificate (PEM).
        2. Loads a PCA private key (PEM, optionally encrypted).
        3. Generates a new key pair.
        4. Builds and signs a leaf certificate.
        5. Writes:
            - The signed certificate (PEM) to output_cert_file
            - The private key (PKCS8 PEM, optionally encrypted) to output_key_file

    Parameters
    ----------
    pca_cert_file : str
        Path to PCA (issuer) certificate in PEM format.

    pca_cert_key : str
        Path to PCA private key in PEM format.

    output_cert_cn : str
        Common Name (CN) for the generated certificate.

    output_cert_file : str
        Output path for generated certificate (PEM).

    output_key_file : str
        Output path for generated private key (PKCS8 PEM).

    algorithm : str
        Name of algorithm - allowed is one of "Ed448", "Ed25519", "RSA2048", "RSA3072", "RSA4096".

    pca_cert_password : Optional[str]
        Password for decrypting PCA private key (if encrypted).

    output_cert_password : Optional[str]
        Password used to encrypt the generated private key.

    validity_days : int
        Validity period of generated certificate (default: 365 days).

    allow_empty_on_error : bool
        If True:
            - Errors do NOT raise exceptions.
            - Empty certificate and key files are generated.
            - Intended for negative testing of DUT in TestSuite.
        If False:
            - Any error raises CertificateGenerationError.

    Security Notes
    --------------
    - Only Ed448 (EdDSA) keys are supported.
    - Signing uses algorithm=None as required by EdDSA.
    - Strict validation ensures key/certificate algorithm consistency.
    - No deprecated cryptography backend APIs are used.
    """

    def _b(v: Optional[str]) -> Optional[bytes]:
        """
        Convert string password to UTF-8 bytes if provided.

        Returns None if input is None.
        """
        return v.encode("utf-8") if v else None

    pca_cert_password_b = _b(pca_cert_password)
    output_cert_password_b = _b(output_cert_password)

    def save_file(path: str, content: bytes) -> None:
        """
        Write file safely, replacing existing file if present.
        Ensures parent directory exists.
        """
        directory = os.path.dirname(path)

        if directory:
            os.makedirs(directory, exist_ok=True)

        if os.path.exists(path):
            os.remove(path)

        with open(path, "wb") as f:
            f.write(content)

    def fail_or_empty(message: str, exc: Exception | None = None) -> bool:
        """
        Handle failure according to strictness mode.

        If allow_empty_on_error is True:
            - Logs error
            - Generates empty certificate and key files
            - Returns True (caller should stop execution)

        If allow_empty_on_error is False:
            - Raises CertificateGenerationError

        Returns
        -------
        bool
            True if empty artifacts were generated and execution
            should terminate silently.
        """
        full_msg = f"❌ Certificate generation error: {message}"
        if exc:
            full_msg += f"\n   → {exc}"

        print(full_msg)

        if allow_empty_on_error:
            print("⚠️ allow_empty_on_error=True → generating empty cert/key files.")
            save_file(output_cert_file, b"")
            save_file(output_key_file, b"")
            return True
        else:
            raise CertificateGenerationError(full_msg) from exc

    try:
        expected_key_type = _expected_key_type(algorithm)
    except ValueError as e:
        if fail_or_empty(str(e), e):
            return

    # --------------------------------------------------
    # Load PCA Certificate
    # --------------------------------------------------
    try:
        with open(pca_cert_file, "rb") as f:
            pca_cert = x509.load_pem_x509_certificate(f.read())
    except Exception as e:
        if fail_or_empty(f"Failed to load PCA certificate: {pca_cert_file}", e):
            return

    # --------------------------------------------------
    # Load PCA Private Key
    # --------------------------------------------------
    try:
        with open(pca_cert_key, "rb") as f:
            pca_private_key = serialization.load_pem_private_key(
                f.read(),
                password=pca_cert_password_b,
            )
    except Exception as e:
        if fail_or_empty(f"Failed to load PCA private key: {pca_cert_key}", e):
            return

    if not isinstance(pca_private_key, expected_key_type):
        if fail_or_empty(
            f'PCA key "{pca_cert_key}" does not match algorithm="{algorithm}" '
            f"(expected {expected_key_type.__name__}, got {type(pca_private_key).__name__})"
        ):
            return

    # Validate PCA certificate public key type
    try:
        issuer_pub = pca_cert.public_key()
        if not isinstance(issuer_pub, pca_private_key.public_key().__class__):
            if fail_or_empty(
                f'PCA certificate "{pca_cert_file}" public key type does not match its private key type.'
            ):
                return
    except Exception as e:
        if fail_or_empty("Failed to inspect PCA certificate public key", e):
            return

    # --------------------------------------------------
    # Generate Leaf Private Key
    # --------------------------------------------------
    leaf_private_key: None
    try:
        leaf_private_key = _generate_leaf_key(algorithm)
    except Exception as e:
        if fail_or_empty("Failed to generate leaf private key", e):
            return

    # Serialize Leaf Private Key
    leaf_private_key_pem: None | bytes = None
    try:
        if leaf_private_key:
            encryption = (
                serialization.BestAvailableEncryption(output_cert_password_b)
                if output_cert_password_b
                else serialization.NoEncryption()
            )

            leaf_private_key_pem = leaf_private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=encryption,
            )
    except Exception as e:
        if fail_or_empty("Failed to serialize leaf private key", e):
            return

    # --------------------------------------------------
    # Build and Sign Certificate
    # --------------------------------------------------
    cert = None
    try:
        if leaf_private_key:
            subject = x509.Name(
                [
                    x509.NameAttribute(NameOID.COMMON_NAME, output_cert_cn.strip()),
                ]
            )

            now = datetime.utcnow()
            sign_hash = _signing_hash_algorithm(algorithm)

            cert = (
                x509.CertificateBuilder()
                .subject_name(subject)
                .issuer_name(pca_cert.subject)
                .public_key(leaf_private_key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now)
                .not_valid_after(now + timedelta(days=validity_days))
                .add_extension(
                    x509.BasicConstraints(ca=False, path_length=None),
                    critical=True,
                )
                .sign(private_key=pca_private_key, algorithm=sign_hash)
            )
    except Exception as e:
        if fail_or_empty("Failed to build/sign certificate", e):
            return

    # --------------------------------------------------
    # Write Output Files
    # --------------------------------------------------
    try:
        if cert:
            save_file(output_cert_file, cert.public_bytes(serialization.Encoding.PEM))
        else:
            raise Exception("No Certificate to save")

        if leaf_private_key_pem:
            save_file(output_key_file, leaf_private_key_pem)
        else:
            raise Exception("No Private Key to save")
    except Exception as e:
        if fail_or_empty("Failed to write output files", e):
            return

    print(f"✅ Certificate saved to {output_cert_file}")
    print(f"✅ Private key saved to {output_key_file}")


def get_file_string_content(path: str) -> str:
    path = path.removeprefix("file.")
    path = path.removeprefix("var.")
    output = ""
    if path and Path(path).exists():
        with open(path, "r") as file:
            output = file.read()
    return output


def get_first_certificate_body(cert: str) -> str:
    body: List[Any] = []
    for line in cert.strip().splitlines():
        if not any(
            marker in line for marker in ["BEGIN CERTIFICATE", "END CERTIFICATE"]
        ):
            body.append(line)
        if "END CERTIFICATE" in line:
            break
    return "".join(body)


def generate_source_id(address: list | str | None) -> str:
    if isinstance(address, list) and len(address) > 0:
        address = next((a for a in address if a), None)
    if not address:
        print("⚠️ Could not find FQDN or IP while generating source-ID")
        return ""
    return f"testsourceid{str(time.time()).replace('.', '')}@{address}"


def get_list_from_json(json_source: str | dict, json_param: str) -> list:
    data = {}
    if isinstance(json_source, str):
        data = json.loads(json_source)
    elif isinstance(json_source, dict):
        data = json_source
    if json_param in data.keys():
        result = data.get(json_param)
        if isinstance(result, list):
            return result
        elif isinstance(result, str):
            return [result]
    return []


def replace_string_in_jws_json(
    json_input_file: str,
    param_name: str,
    replace_from: str,
    replace_to: str,
    output_file: str,
):
    """
    Decodes specified JWS JSON parameter, then replaces replace_from to replace_to and encodes back to base64URL
    :param json_input_file: Path to the input JSON file.
    :param param_name: JWS JSON parameter for replacing string in its value
    :param replace_from: string to replace
    :param replace_to: replacement string
    :param output_file: Path to the output JSON file.
    """
    try:
        with open(json_input_file, "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"❌ File not found: {json_input_file}")
        return
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON: {e}")
        return
    param_data = data.get(param_name, "")
    padding_needed = 4 - (len(param_data) % 4)
    if padding_needed and padding_needed != 4:
        param_data += "=" * padding_needed
    replaced_payload = base64.b64decode(param_data).decode("utf-8")
    replaced_payload = replaced_payload.replace(replace_from, replace_to)
    replaced_payload = (
        base64.urlsafe_b64encode(replaced_payload.encode()).decode().rstrip("=")
    )
    data[param_name] = replaced_payload
    try:
        if os.path.exists(output_file):
            os.remove(output_file)
            print(f"⚠️ File exists, removing {output_file}")
        with open(output_file, "w") as f:
            json.dump(data, f, indent=4)
        print(f"✅ Output saved to: {output_file}")
    except Exception as e:
        print(f"❌ Failed to write output: {e}")


def save_to_file(input_str: str, filename: str):
    try:
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        with open(filename, "w", encoding="utf-8") as f:
            f.write(input_str)
    except (FileNotFoundError, PermissionError, OSError, Exception):
        print(f"❌ Error occurred while saving to file: {filename}")


def build_certificate_chain(cert_filenames: list, output_filename: str):
    certs: List[Any] = []
    for file in cert_filenames:
        try:
            with open(file, "r", encoding="utf-8") as f:
                read = f.read().strip()
                if not [cert for cert in certs if read in cert]:
                    certs.append(read)
        except (FileNotFoundError, PermissionError, OSError, Exception):
            print(f"❌ Error occurred while reading file: {file}")
    save_to_file("\n".join(certs), output_filename)


def generate_future_timestamp(seconds_ahead: int) -> str:
    now = datetime.now().astimezone()
    out = now + timedelta(seconds=seconds_ahead)
    return out.isoformat(timespec="milliseconds")


def generate_identifier(identifier_type: str, fqdn: str, set_default: str = "") -> str:
    identifiers = {
        "callid": "urn:emergency:uid:callid",
        "incidentid": "urn:emergency:uid:incidentid",
        "logid": "urn:emergency:uid:logid",
    }
    if identifier_type.lower() not in identifiers.keys():
        print(
            f"❌ [generate_identifier] Unknown type provided: '{identifier_type}', returning None"
        )
        return ""
    if not fqdn or not is_valid_fqdn(fqdn):
        if not set_default:
            print(
                f"❌ [generate_identifier] Incorrect FQDN provided '{fqdn}', returning None"
            )
            return ""
        elif set_default.lower() == "true":
            print(
                f"⚠️ [generate_identifier] Incorrect FQDN provided: '{fqdn}', "
                f"returning default 'default-fqdn.ng911.example'"
            )
            fqdn = "default-fqdn.ng911.example"
    length = random.randint(10, 32)
    alphabet = string.ascii_letters + string.digits
    string_id = "".join(secrets.choice(alphabet) for _ in range(length))
    return f"{identifiers[identifier_type]}:{string_id}:{fqdn}"


def get_address(addresses: list) -> str:
    """
    From given addresses tries to find FQDN at first, if failed then uses first IP
    :addresses: list of str being IP or FQDN.
    :return: FQDN or first IP from given list
    """
    fqdn = next((addr for addr in addresses if is_valid_fqdn(addr)), "")
    ip = next(
        (addr for addr in addresses if validate_ip_port_combo(f"{addr}:5060")), ""
    )
    if fqdn:
        return fqdn
    return ip


def get_interface_address(interface_name: str, lab_config: dict) -> str:
    """
    Gets FQDN of IP of given interface name
    :interface_name: f.e. IF_OSP_BCF
    :return: FQDN or IP address
    """
    if len(interface_name.split("_")) != 3 and not interface_name.endswith("_PRS"):
        print(f"❌ Given interface name is incorrect: {interface_name}")
        return ""
    entity = "PROX" if interface_name.endswith("_PRS") else interface_name.split("_")[1]
    interfaces = extract_from_config(
        lab_config["lab_config"]["entities"], "interfaces", "name", entity
    )
    fqdn = extract_from_config(interfaces, "fqdn", "name", interface_name)
    ip = extract_from_config(interfaces, "ip", "name", interface_name)
    return get_address([fqdn, ip])


def get_interface_port_number(
    interface_name: str, protocol: str, lab_config: dict
) -> str:
    """
    Gets port number of given interface name and specified protocol
    :interface_name: e.g. IF_OSP_BCF
    :protocol: e.g. SIP
    :return: port number
    """
    if len(interface_name.split("_")) != 3 and not interface_name.endswith("_PRS"):
        print(f"❌ Given interface name is incorrect: {interface_name}")
        return ""
    if protocol not in PacketTypeEnum.list():
        print(f"❌ Given protocol name is incorrect: {protocol}")
        return ""
    entity = "PROX" if interface_name.endswith("_PRS") else interface_name.split("_")[1]
    interfaces = extract_from_config(
        lab_config["lab_config"]["entities"], "interfaces", "name", entity
    )
    port_mapping = extract_from_config(
        interfaces, "port_mapping", "name", interface_name
    )
    port = extract_from_config(port_mapping, "port", "protocol", protocol)
    return str(port)


def encode_base64url(payload: str, lab_config: dict) -> str:
    raw = payload.encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def get_first_file_line_containing_text(
    path: str,
    text: str,
    ignore_case: bool = False,
) -> str:
    """
    Return the first line of the file at `path` that contains `text`.

    :path: string with path to the text file
    :text: string to find within the file
    :return: str value with the first line containing 'text' or ""
    """
    if not text:
        return ""

    if ignore_case:
        text = text.lower()

    for line in get_file_string_content(path).splitlines():
        line_text = line.lower() if ignore_case else line
        if text in line_text:
            return line
    return ""


def extract_text_between(text: str, start: str, end: str) -> str:
    """Return every substring enclosed between `start` and `end'"""
    if not text or not start or not end:
        return ""

    start_pos = text.find(start)
    if start_pos == -1:
        return ""
    start_pos += len(start)

    end_pos = text.find(end, start_pos)
    return text[start_pos:end_pos] if end_pos != -1 else ""
