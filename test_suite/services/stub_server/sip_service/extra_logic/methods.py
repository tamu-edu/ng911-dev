import os
import re
import string
import random
import uuid
import secrets
from . import utils
from typing import Callable


def forward_message(message: str, ctx: dict) -> str:
    return message


def rewrite_invite_for_bcf(invite_text: str, ctx: dict) -> str:
    if not invite_text:
        ctx["log"].info("[methods] SIP INVITE text for BCF rewriting not found")
        return ""
    out = invite_text
    vars = {
        "BCF_FQDN": ctx.get("vars", {}).get("BCF_FQDN", "bcf.example.com"),
        "ESRP_FQDN": ctx.get("vars", {}).get("ESRP_FQDN", "esrp.example.com"),
    }

    actions = [
        (utils.replace_header_field_value, out, "Request_URI", "urn:service:sos"),
        (utils.replace_header_field_value, out, "To", "urn:service:sos"),
        (utils.add_header_field, out, "Route", f"<{vars['ESRP_FQDN']}>;lr"),
        # (utils.add_header_field, out, "Via", f"<{vars['BCF_FQDN']}>;lr"),
        (
            utils.add_or_replace_header_field,
            out,
            "Contact",
            f"<bcf@{vars['BCF_FQDN']}>",
        ),
        (
            utils.add_header_field_if_not_exist,
            out,
            "Call-Info",
            utils.generate_identifier("callid", vars["BCF_FQDN"]),
            {"purpose": "emergency-CallId"},
            ":callid:",
        ),
        (
            utils.add_header_field_if_not_exist,
            out,
            "Call-Info",
            utils.generate_identifier("incidentid", vars["BCF_FQDN"]),
            {"purpose": "emergency-IncidentId"},
            ":incidentid:",
        ),
        (utils.add_or_replace_header_field, out, "Resource-Priority", "esnet.1"),
    ]
    for action in actions:
        _action_method: Callable = action[0]
        out = _action_method(out, *action[2:])
    return out


def rewrite_invite_for_esrp(invite_text: str, ctx: dict) -> str:
    if not invite_text:
        ctx["log"].info("[methods] SIP INVITE text for ESRP rewriting not found")
        return ""

    out = invite_text
    ctx_vars = {
        "BCF_FQDN": ctx.get("vars", {}).get("BCF_FQDN", "bcf.example.com"),
        "ESRP_FQDN": ctx.get("vars", {}).get("ESRP_FQDN", "esrp.example.com"),
        "CHE_FQDN": ctx.get("vars", {}).get("CHE_FQDN", "che.example.com"),
        "CHE_tel": ctx.get("vars", {}).get("CHE_tel", "+10987654321"),
    }
    repo_path = os.path.abspath(__file__).split("test_suite/")[0]
    default_location_xml_file_path = (
        repo_path.removesuffix("/")
        + "/test_suite/test_files/HTTP_messages/HTTP_HELD/Default_location"
    )
    try:
        with open(default_location_xml_file_path, "r", encoding="utf-8") as f:
            default_location_xml = f.read()
    except Exception:
        ctx["log"].info(
            f"[methods] Error opening a file: {default_location_xml_file_path}, "
            f"setting default location XML to None"
        )
        default_location_xml = ""

    actions = [
        (utils.replace_header_field_value, out, "Request_URI", "urn:service:sos"),
        (utils.replace_header_field_value, out, "To", "urn:service:sos"),
        (
            utils.add_header_field,
            out,
            "Route",
            f"<sip:{ctx_vars['CHE_tel']}@{ctx_vars['CHE_FQDN']}>;lr",
        ),
        (utils.add_header_field, out, "Via", f"<{ctx_vars['ESRP_FQDN']}>;lr"),
        (
            utils.add_or_replace_header_field,
            out,
            "Contact",
            f"<esrp@{ctx_vars['ESRP_FQDN']}>",
        ),
        (
            utils.add_header_field_if_not_exist,
            out,
            "Call-Info",
            utils.generate_identifier("callid", ctx_vars["ESRP_FQDN"]),
            {"purpose": "emergency-CallId"},
            ":callid:",
        ),
        (
            utils.add_header_field_if_not_exist,
            out,
            "Call-Info",
            utils.generate_identifier("incidentid", ctx_vars["ESRP_FQDN"]),
            {"purpose": "emergency-IncidentId"},
            ":incidentid:",
        ),
        (utils.add_header_field_if_not_exist, out, "Resource-Priority", "esnet.1"),
        (
            utils.add_message_body_if_not_exist,
            out,
            "application/pidf+xml",
            default_location_xml,
        ),
    ]
    for action in actions:
        _action_method: Callable = action[0]
        out = _action_method(out, *action[2:])
    return out


def rewrite_invite_for_esrp_add_conference_id(invite_text: str, ctx: dict) -> str:
    out = rewrite_invite_for_esrp(invite_text, ctx)
    ctx_vars = {
        "conference_id": ctx.get("vars", {}).get(
            "conference_id", "conferenceng911test123"
        ),
        "ESRP_FQDN": ctx.get("vars", {}).get("ESRP_FQDN", "esrp.example.com"),
    }
    return utils.add_or_replace_header_field(
        out, "Contact", f"{ctx_vars['conference_id']}@{ctx_vars['ESRP_FQDN']};isfocus"
    )


def save(message_text: str, ctx: dict) -> str:
    """
    Save whole incoming message into ctx["vars"][<ctx_key>] for later use.
    <operate method_name="save" ctx_key="INVITE_FROM_BCF" />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    ctx["vars"][key] = message_text
    ctx["log"].info("[methods.save] stored message under vars[%r]", key)
    # usually just return original message text (or something else if needed)
    return message_text


def save_sdp_attribute_value(message_text: str, ctx: dict) -> str:
    """
    Saves the value of an SDP attribute into ctx["vars"][<ctx_key>].

    Example:
    <operate
        method_name="save_sdp_attribute_value"
        attribute_name="a=path"
        ctx_key="remote_msrp_path"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    attribute_name = (params.get("attribute_name") or "").strip()

    if not attribute_name:
        return message_text

    prefix = attribute_name.rstrip(":") + ":"

    for line in message_text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith(prefix.lower()):
            ctx["vars"][key] = stripped[len(prefix) :].strip()
            break

    return message_text


def save_header_field(message_text: str, ctx: dict) -> str:
    """
    Saves specified header field from incoming message into ctx["vars"][<ctx_key>] for later use. Example:
    <operate
        method_name="save_header_field"
        header_field_name="To"
        ctx_key="last_To"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    header_field_name = params.get("header_field_name")
    line_ending = None
    if match := re.search(r"\r\n|\r|\n", message_text):
        line_ending = match.group()
    header_fields = ""
    for line in message_text.splitlines():
        if header_field_name.lower() + ":" in line.lower():
            header_fields += (line_ending + line) if header_fields else line
    if header_fields:
        ctx["vars"][key] = header_fields
    return message_text


def save_header_field_value(message_text: str, ctx: dict) -> str:
    """
    Saves value of specified header field from incoming message into ctx["vars"][<ctx_key>] for later use. Example:
    <operate
        method_name="save_header_field_value"
        header_field_name="Call-ID:"
        without_params="True"
        ctx_key="CALL_ID"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    header_field_name = params.get("header_field_name")
    without_params = params.get("without_params", "")
    for line in message_text.splitlines():
        if header_field_name.lower() in line.lower():
            header_value = line.split(": ")[1]
            if without_params.strip().lower() == "true":
                header_value = (
                    header_value.split(";")[0].replace("<", "").replace(">", "")
                )
            ctx["vars"][key] = header_value
    return message_text


def save_header_field_param_value(message_text: str, ctx: dict) -> str:
    """
    Saves value of specified param value for a header field from incoming message into ctx["vars"][<ctx_key>]
    for later use. Example:
    <operate
        method_name="save_header_field_param_value"
        header_field_name="From:"
        param_name="tag"
        ctx_key="FROM_TAG"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    header_field_name = params.get("header_field_name")
    param = (
        ";" + params.get("param_name").lower().replace(";", "").replace("=", "") + "="
    )
    for line in message_text.splitlines():
        if header_field_name.lower() in line.lower():
            if param in line.lower():
                ctx["vars"][key] = (
                    line.split(": ")[1].split(param)[1].split(";")[0].strip()
                )
    return message_text


def substitute(message_text: str, ctx: dict) -> str:
    """
    Example:
    <operate
        method_name="substitute"
        line_to_substitute="Contact:"
        value_from_ctx="INVITE_FROM_BCF"
        key_1="foo"
        key_2="bar"
    />
    """
    p = ctx.get("operate", {}).get("params", {})
    line_prefix = p.get("line_to_substitute", "")
    from_ctx_key = p.get("value_from_ctx")

    if not line_prefix or not from_ctx_key:
        return message_text

    stored = ctx["vars"].get(from_ctx_key, "")
    if not stored:
        return message_text

    # very simple example: replace the whole line that starts with line_prefix
    lines = message_text.split("\r\n")
    new_lines = []
    for line in lines:
        if line.startswith(line_prefix):
            # here you can build whatever you want from `stored` + p["key_1"] etc.
            new_lines.append(f"{line_prefix} {stored}")
        else:
            new_lines.append(line)
    return "\r\n".join(new_lines)


def prepare_invite(message_text: str, ctx: dict) -> str:
    """EXAMPLE"""
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key")

    # any custom logic: log, tweak headers, inject smth from ctx["vars"], etc.
    ctx["log"].info("[prepare_invite] called with ctx_key=%r", key)

    # example: replace a marker in body using some vars
    body_key = params.get("body_from_var")
    if body_key and body_key in ctx["vars"]:
        marker = "${BODY_FROM_VAR}"
        message_text = message_text.replace(marker, ctx["vars"][body_key])

    return message_text


def replace_string(message_text: str, ctx: dict) -> str:
    if not message_text:
        ctx["log"].info("[methods] Message text for replacing string not found")
        return ""
    replace_from = ctx.get("operate", {}).get("params", {}).get("replace_from", {})
    replace_to = ctx.get("operate", {}).get("params", {}).get("replace_to", {})
    if (
        not isinstance(replace_from, str)
        or not isinstance(replace_to, str)
        or not replace_from
        or not replace_to
    ):
        ctx["log"].info(
            "[methods] Some of string params for replacing in message are missing"
        )
        return ""
    return message_text.replace(replace_from, replace_to)


def prepare_notify_body(message_text: str, ctx: dict) -> str:
    """
    Basing on Event header field value generates appropriate SIP NOTIFY JSON body for later use
    with ctx["vars"][<ctx_key_notify_body>] also calculates Content-Length and saves to
    ctx["vars"][<ctx_key_content_length>].
    Example:
    <operate
        method_name="prepare_notify_body"
        ctx_key_notify_body="NOTIFY_JSON"
        ctx_key_content_length="NOTIFY_JSON_LENGTH"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    notify_body_var_name = params.get("ctx_key_notify_body")
    notify_content_length_var_name = params.get("ctx_key_content_length")
    event = None
    for line in message_text.splitlines():
        if line.startswith("Event: "):
            event = line.removeprefix("Event: ")
    if not event:
        ctx["log"].info(
            "[methods][prepare_notify_body] Failed to find Event header field in received SIP message!"
        )
        return message_text
    if "emergency-ElementState" in event:
        event = "ElementState"
    elif "emergency-ServiceState" in event:
        event = "ServiceState"
    else:
        ctx["log"].info(
            f"[methods][prepare_notify_body] Event {event} is not supported!"
        )
        return message_text

    repo_path = os.path.abspath(__file__).split("test_suite/")[0]
    json_source_file = (
        repo_path.removesuffix("/")
        + f"/test_suite/test_files/JSON/other/{event}_example.json"
    )
    try:
        with open(json_source_file, "r", encoding="utf-8") as f:
            message_body = f.read()
            ctx["vars"][notify_body_var_name] = message_body
            ctx["vars"][notify_content_length_var_name] = len(message_body)
    except Exception:
        ctx["log"].info(
            f"[methods][prepare_notify_body] Error opening a file: {json_source_file}, "
            f"SIP NOTIFY will not contain message_body"
        )
    return message_text


def generate_tag_id(message_text: str, ctx: dict) -> str:
    """
    Generates tag ID into ctx["vars"][<ctx_key>] for later use. Example:
    <operate
        method_name="generate_tag_id"
        ctx_key="To_tag"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    chars = string.ascii_letters + string.digits
    length = random.randint(8, 12)
    ctx["vars"][key] = "".join(random.choices(chars, k=length))
    return message_text


def generate_call_id_user_part(message_text: str, ctx: dict) -> str:
    """
    Generates user part of the Call ID into ctx["vars"][<ctx_key>] for later use. Example:
    <operate
        method_name="generate_call_id_user_part"
        ctx_key="Call_ID"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    ctx["vars"][key] = uuid.uuid4().hex
    return message_text


def generate_branch_id(message_text: str, ctx: dict) -> str:
    """
    Generates branch ID into ctx["vars"][<ctx_key>] for later use. Example:
    <operate
        method_name="generate_branch_id"
        ctx_key="branch_id"
    />
    """
    params = ctx.get("operate", {}).get("params", {})
    key = params.get("ctx_key", "LAST_MESSAGE")
    # "z9hG4bK" is a "Magic Cookie" signaling RFC 3261 compliance
    ctx["vars"][key] = "z9hG4bK" + secrets.token_hex(8)
    return message_text
