import audioop
import re
import wave

from services.aux_services.sip_msg_body_services import (
    extract_header_field_value_from_raw_body,
)
from services.aux_services.message_services import (
    get_header_field_value,
    extract_all_contents_from_message_body,
)
from services.aux_services.sdp_services import extract_sdp_from_message_body
from services.stub_server.sip_service.secure_media import SRTPContext


def validate_method_sent(stimulus_message, expected_method: str = "INVITE") -> str:
    try:
        assert stimulus_message, f"NOT RUN -> OSP stub never sent {expected_method}"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        method = getattr(stimulus_message.sip, "method", None)
        assert (
            method == expected_method
        ), f"FAILED -> expected {expected_method}, got {method}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_custom_header_present(
    stimulus_message, header_name: str, expected_value: str
) -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the message"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        sip = stimulus_message.sip
        assert hasattr(
            sip, "msg_hdr"
        ), "FAILED -> captured SIP message has no raw headers (msg_hdr)"
        value = extract_header_field_value_from_raw_body(header_name, sip.msg_hdr)
        assert (
            value == expected_value
        ), f"FAILED -> expected {header_name}: {expected_value}, got: {value!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_content_length_and_body(stimulus_message, expected_body: str) -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the message"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        sip = stimulus_message.sip
        content_length = get_header_field_value(stimulus_message, "Content-Length")
        assert content_length is not None, "FAILED -> Content-Length header missing"
        assert hasattr(sip, "msg_body"), "FAILED -> captured message has no body"
        body_bytes = bytes.fromhex(sip.msg_body.replace(":", ""))
        assert int(content_length) == len(body_bytes), (
            f"FAILED -> Content-Length mismatch: header says {content_length}, "
            f"actual captured body is {len(body_bytes)} bytes"
        )
        assert (
            body_bytes.decode("utf-8", errors="ignore").strip() == expected_body
        ), f"FAILED -> expected body {expected_body!r}, got {body_bytes!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_sdp_body_present(stimulus_message, expected_media: str = "m=audio") -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the message"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        sdp = extract_sdp_from_message_body(stimulus_message)
        assert sdp, "FAILED -> no SDP body found in captured message"
        assert "v=0" in sdp, f"FAILED -> SDP missing v=0 line, got: {sdp!r}"
        assert (
            expected_media in sdp
        ), f"FAILED -> SDP missing expected media line {expected_media!r}, got: {sdp!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_message_matching(stimulus_message, reply_message) -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the INVITE"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> stimulus is not a SIP message"
        assert reply_message, "FAILED -> BCF stub never sent the reply MESSAGE"
        assert hasattr(reply_message, "sip"), "FAILED -> reply is not a SIP message"

        original_call_id = get_header_field_value(stimulus_message, "Call-ID")
        assert original_call_id, "FAILED -> original message has no Call-ID"

        extracted_value = get_header_field_value(reply_message, "X-Extracted-Call-ID")
        assert (
            extracted_value
        ), "FAILED -> reply message has no X-Extracted-Call-ID header"

        assert extracted_value == original_call_id, (
            f"FAILED -> ereg/assign mismatch: original Call-ID={original_call_id!r}, "
            f"extracted+reflected={extracted_value!r}"
        )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_optional_timeout_did_not_block(stimulus_message) -> str:
    try:
        assert (
            stimulus_message
        ), "NOT RUN -> process likely hung/crashed on the optional recv timeout"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_sip_vars_rendered(
    stimulus_message,
    expected_local_ip,
    expected_local_port,
    expected_remote_ip,
    expected_remote_port,
) -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the message"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        sip = stimulus_message.sip
        assert hasattr(
            sip, "msg_hdr"
        ), "FAILED -> captured SIP message has no raw headers (msg_hdr)"
        msg_hdr = sip.msg_hdr

        def full_header_value(header_name: str) -> str:
            m = re.search(rf"{header_name}:\s*([^\r\n]+)", msg_hdr)
            return m.group(1) if m else ""

        via = full_header_value("Via")
        contact = full_header_value("Contact")
        to_hdr = full_header_value("To")
        local_hostport = f"{expected_local_ip}:{expected_local_port}"
        remote_hostport = f"{expected_remote_ip}:{expected_remote_port}"
        assert (
            local_hostport in via
        ), f"FAILED -> [local_ip]/[local_port] not reflected in Via, got: {via!r}"
        assert (
            local_hostport in contact
        ), f"FAILED -> [local_ip]/[local_port] not reflected in Contact, got: {contact!r}"
        assert (
            remote_hostport in to_hdr
        ), f"FAILED -> [remote_ip]/[remote_port] not reflected in To, got: {to_hdr!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_dialog_identity_stable(stimulus_message, second_message) -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the INVITE"
        assert second_message, "NOT RUN -> OSP stub never sent the BYE"

        call_id_1 = get_header_field_value(stimulus_message, "Call-ID")
        call_id_2 = get_header_field_value(second_message, "Call-ID")
        assert (
            call_id_1 and call_id_1 == call_id_2
        ), f"FAILED -> [call_id] changed across messages: {call_id_1!r} vs {call_id_2!r}"

        from_1 = get_header_field_value(stimulus_message, "From") or ""
        from_2 = get_header_field_value(second_message, "From") or ""
        assert (
            "tag=" in from_1 and "tag=" in from_2
        ), "FAILED -> From header missing tag"
        tag_1 = from_1.split("tag=")[-1].strip()
        tag_2 = from_2.split("tag=")[-1].strip()
        assert (
            tag_1 == tag_2
        ), f"FAILED -> [from_tag] changed across messages: {tag_1!r} vs {tag_2!r}"

        cseq_1 = (get_header_field_value(stimulus_message, "CSeq") or "").split()
        cseq_2 = (get_header_field_value(second_message, "CSeq") or "").split()
        assert (
            cseq_1 and cseq_1[0] == "1"
        ), f"FAILED -> expected initial [cseq]=1, got {cseq_1}"
        assert (
            cseq_2 and cseq_2[0] == "2"
        ), f"FAILED -> expected [cseq] after <Set> to be 2, got {cseq_2}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_peer_vars_populated(
    stimulus_message, reply_message, expected_peer: str
) -> str:
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the INVITE"
        assert (
            reply_message
        ), "FAILED -> BCF stub never sent the reply that uses [peer_ip]/[peer_port]"
        assert hasattr(reply_message, "sip"), "FAILED -> reply is not a SIP message"
        sip = reply_message.sip
        assert hasattr(sip, "msg_hdr"), "FAILED -> reply has no raw headers"
        peer_seen = extract_header_field_value_from_raw_body("X-Peer-Seen", sip.msg_hdr)
        assert (
            peer_seen == expected_peer
        ), f"FAILED -> [peer_ip]/[peer_port] mismatch: expected {expected_peer!r}, got {peer_seen!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_multipart_body_present(stimulus_message, expected_parts: list) -> str:
    """expected_parts: list of {"content_type": str, "body_contains": str}, in order."""
    try:
        assert stimulus_message, "NOT RUN -> OSP stub never sent the message"
        assert hasattr(
            stimulus_message, "sip"
        ), "FAILED -> captured message is not a SIP message"
        parts = extract_all_contents_from_message_body(stimulus_message)
        assert (
            parts
        ), "FAILED -> extract_all_contents_from_message_body returned no parts at all"
        assert len(parts) == len(
            expected_parts
        ), f"FAILED -> expected {len(expected_parts)} parts, got {len(parts)}: {parts!r}"
        for i, expected in enumerate(expected_parts):
            actual = parts[i]
            assert actual.get("Content-Type") == expected["content_type"], (
                f"FAILED -> part {i} Content-Type mismatch: expected {expected['content_type']!r}, "
                f"got {actual.get('Content-Type')!r}"
            )
            assert expected["body_contains"] in (
                actual.get("body") or ""
            ), f"FAILED -> part {i} body missing {expected['body_contains']!r}, got {actual.get('body')!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_retransmission_occurred(
    matching_messages: list, expected_min_count: int = 2
) -> str:
    try:
        assert matching_messages, "NOT RUN -> OSP stub never sent the INVITE at all"
        count = len(matching_messages)
        assert count >= expected_min_count, (
            f"FAILED -> engine did not retransmit the unanswered INVITE: only {count} "
            f"copy/copies seen on the wire (need >= {expected_min_count} to prove a retransmission "
            f"actually happened). No SIP-layer retransmission timer exists in scenario_runner.py's "
            f"_await() - it only polls the inbox for the configured timeout and never resends "
            f"the original message."
        )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_pause_delayed_send(
    matching_messages: list,
    expected_pause_seconds: float,
    tolerance_seconds: float = 1.0,
) -> str:
    try:
        assert matching_messages, "NOT RUN -> OSP stub never sent any message"
        assert (
            len(matching_messages) == 2
        ), f"FAILED -> expected exactly 2 messages (one before, one after the pause), got {len(matching_messages)}"
        ordered = sorted(matching_messages, key=lambda m: m.sniff_time)
        gap = (ordered[1].sniff_time - ordered[0].sniff_time).total_seconds()
        assert gap >= (expected_pause_seconds - tolerance_seconds), (
            f"FAILED -> gap between the two messages was {gap:.3f}s, expected at least "
            f"~{expected_pause_seconds - tolerance_seconds:.1f}s: <pause milliseconds=.../> did not block long enough"
        )
        assert gap <= (expected_pause_seconds + tolerance_seconds * 3), (
            f"FAILED -> gap between the two messages was {gap:.3f}s, far more than the requested "
            f"~{expected_pause_seconds}s: <pause> blocked much longer than configured"
        )
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_goto_skipped_step(
    matching_messages: list, expected_cseq_sequence: list, forbidden_cseq_values: list
) -> str:
    try:
        assert matching_messages, "NOT RUN -> OSP stub never sent any message"
        cseqs = []
        for msg in matching_messages:
            cseq_hdr = get_header_field_value(msg, "CSeq") or ""
            cseqs.append(cseq_hdr.split()[0] if cseq_hdr else None)
        assert cseqs == expected_cseq_sequence, (
            f"FAILED -> expected CSeq sequence {expected_cseq_sequence} on the wire, got {cseqs}: "
            f"<goto>/<label> did not skip the step as expected"
        )
        for forbidden in forbidden_cseq_values:
            assert (
                forbidden not in cseqs
            ), f"FAILED -> CSeq {forbidden} was sent even though <goto> should have skipped that step entirely"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def parse_rtp_header(udp_payload_hex) -> dict | None:
    """
    Minimal RTP (RFC 3550) header parser working directly off the raw UDP
    payload hex string pyshark always exposes (packet.udp.payload) --
    independent of whether tshark's RTP dissector is active for this port.

    RT_001 runs stub servers in direct mode, not I/O/proxy mode, so
    PcapCaptureService never emits a Decode-As rule for arbitrary RTP
    ports (see PcapCaptureService._get_decode_as_params: "if not
    self._io_mode: return []") -- packet.rtp is never populated here.
    Reading the raw UDP bytes ourselves sidesteps that entirely.
    """
    try:
        raw = bytes.fromhex(str(udp_payload_hex).replace(":", ""))
    except (ValueError, AttributeError):
        return None
    if len(raw) < 12:
        return None
    version = (raw[0] >> 6) & 0b11
    if version != 2:
        return None
    cc = raw[0] & 0b1111
    marker = (raw[1] >> 7) & 0b1
    payload_type = raw[1] & 0b0111_1111
    seq = int.from_bytes(raw[2:4], "big")
    timestamp = int.from_bytes(raw[4:8], "big")
    ssrc = int.from_bytes(raw[8:12], "big")
    payload_start = 12 + 4 * cc
    return {
        "version": version,
        "marker": marker,
        "payload_type": payload_type,
        "seq": seq,
        "timestamp": timestamp,
        "ssrc": ssrc,
        "payload": raw[payload_start:],
    }


def validate_rtp_plain_echo(injected_packet, echoed_packet) -> str:
    try:
        assert (
            injected_packet
        ), "NOT RUN -> BCF stub never sent the RTP packet to OSP's plain-RTP listener"
        rtp_in = parse_rtp_header(getattr(injected_packet.udp, "payload", None))
        assert (
            rtp_in is not None
        ), "FAILED -> captured packet at OSP's RTP port is not a valid RTP packet (bad header)"
        assert (
            echoed_packet
        ), "FAILED -> OSP's RTP listener (echo=true) never sent anything back to BCF"
        rtp_out = parse_rtp_header(getattr(echoed_packet.udp, "payload", None))
        assert (
            rtp_out is not None
        ), "FAILED -> echoed packet is not a valid RTP packet (bad header)"
        assert (
            rtp_out["payload"] == rtp_in["payload"]
        ), f"FAILED -> echoed payload differs: sent {rtp_in['payload']!r}, echoed {rtp_out['payload']!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_rtp_text_stream(
    text_packets, expected_text: str, expected_payload_type: int, expected_ts_step: int
) -> str:
    try:
        assert (
            text_packets
        ), "NOT RUN -> BCF stub never sent any RTP text packets to OSP's RTP listener"
        parsed = [
            parse_rtp_header(getattr(p.udp, "payload", None)) for p in text_packets
        ]
        assert all(
            parsed
        ), "FAILED -> one or more captured packets at OSP's RTP port are not valid RTP (bad header)"
        parsed.sort(key=lambda h: h["seq"])
        assert len(parsed) == len(
            expected_text
        ), f"FAILED -> expected {len(expected_text)} RTP text packets (split=true, 1 char each), got {len(parsed)}"
        got_pts = [h["payload_type"] for h in parsed]
        assert all(
            pt == expected_payload_type for pt in got_pts
        ), f"FAILED -> payload_type mismatch: expected {expected_payload_type} on every packet, got {got_pts}"
        seqs = [h["seq"] for h in parsed]
        assert seqs == list(
            range(seqs[0], seqs[0] + len(seqs))
        ), f"FAILED -> sequence numbers not consecutive: {seqs}"
        timestamps = [h["timestamp"] for h in parsed]
        deltas = [b - a for a, b in zip(timestamps, timestamps[1:])]
        assert all(
            d == expected_ts_step for d in deltas
        ), f"FAILED -> timestamp step mismatch: expected {expected_ts_step} between consecutive packets, got deltas {deltas}"
        received_text = "".join(
            h["payload"].decode("utf-8", errors="replace") for h in parsed
        )
        assert (
            received_text == expected_text
        ), f"FAILED -> expected text {expected_text!r}, got {received_text!r}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_rtp_proxy_forward(ingress_packet, egress_packet) -> str:
    try:
        assert (
            ingress_packet
        ), "NOT RUN -> OSP stub never sent the RTP packet to BCF's proxy ingress port"
        rtp_in = parse_rtp_header(getattr(ingress_packet.udp, "payload", None))
        assert (
            rtp_in is not None
        ), "FAILED -> packet captured at proxy ingress is not valid RTP (bad header)"
        assert (
            egress_packet
        ), "FAILED -> RTPProxyTransport never forwarded anything to the egress trap listener"
        rtp_out = parse_rtp_header(getattr(egress_packet.udp, "payload", None))
        assert (
            rtp_out is not None
        ), "FAILED -> packet captured at proxy egress is not valid RTP (bad header)"
        assert (
            rtp_out["payload"] == rtp_in["payload"]
        ), f"FAILED -> proxy modified the payload in transit: sent {rtp_in['payload']!r}, forwarded {rtp_out['payload']!r}"
        assert (
            rtp_out["seq"] == rtp_in["seq"]
            and rtp_out["timestamp"] == rtp_in["timestamp"]
            and rtp_out["ssrc"] == rtp_in["ssrc"]
        ), "FAILED -> proxy altered RTP header fields (seq/timestamp/ssrc) instead of forwarding unmodified"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_rtp_audio_stream(
    audio_packets,
    wav_path: str,
    codec: str,
    expected_ssrc: int,
    samples_per_packet: int = 160,
    sample_width: int = 2,
) -> str:
    try:
        assert (
            audio_packets
        ), "NOT RUN -> BCF stub never streamed any RTP audio packets to OSP's listener"
        parsed = [
            parse_rtp_header(getattr(p.udp, "payload", None)) for p in audio_packets
        ]
        assert all(
            parsed
        ), "FAILED -> one or more captured packets are not valid RTP (bad header)"
        parsed.sort(key=lambda h: h["seq"])

        expected_pt = 0 if codec == "pcmu" else 8
        got_pts = [h["payload_type"] for h in parsed]
        assert all(
            pt == expected_pt for pt in got_pts
        ), f"FAILED -> payload_type mismatch: expected {expected_pt} ({codec}), got {got_pts}"

        ssrcs = {h["ssrc"] for h in parsed}
        assert ssrcs == {
            expected_ssrc
        }, f"FAILED -> SSRC not stable/correct across packets: expected {expected_ssrc}, got {ssrcs}"

        seqs = [h["seq"] for h in parsed]
        assert seqs == list(
            range(seqs[0], seqs[0] + len(seqs))
        ), f"FAILED -> sequence numbers not consecutive: {seqs}"

        timestamps = [h["timestamp"] for h in parsed]
        deltas = [b - a for a, b in zip(timestamps, timestamps[1:])]
        assert all(
            d == samples_per_packet for d in deltas
        ), f"FAILED -> RTP timestamp step mismatch: expected {samples_per_packet} samples between packets, got deltas {deltas}"

        # Recompute the exact expected G.711 payload ourselves (not trusting the SUT)
        with wave.open(wav_path, "rb") as wf:
            assert (
                wf.getnchannels() == 1
            ), "FAILED -> test WAV fixture is not mono (test bug, not framework bug)"
            expected_chunks = []
            while True:
                pcm = wf.readframes(samples_per_packet)
                if not pcm:
                    break
                if codec == "pcmu":
                    expected_chunks.append(audioop.lin2ulaw(pcm, sample_width))
                else:
                    expected_chunks.append(audioop.lin2alaw(pcm, sample_width))

        assert len(parsed) == len(expected_chunks), (
            f"FAILED -> expected {len(expected_chunks)} RTP packets (one per {samples_per_packet}-sample chunk "
            f"of the fixture WAV), got {len(parsed)}"
        )

        for i, (h, expected_payload) in enumerate(zip(parsed, expected_chunks)):
            assert h["payload"] == expected_payload, (
                f"FAILED -> packet #{i} payload doesn't match the independently {codec.upper()}-encoded "
                f"fixture audio (data corrupted in transit or encoder mismatch)"
            )

        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_to_tag_rendered(bcf_reply_message, bye_message) -> str:
    try:
        assert (
            bcf_reply_message
        ), "NOT RUN -> BCF stub never sent the dialog-establishing 200 OK"
        assert hasattr(
            bcf_reply_message, "sip"
        ), "FAILED -> captured reply is not a SIP message"
        reply_hdr = bcf_reply_message.sip.msg_hdr

        m = re.search(r"To:.*?;tag=([0-9A-Za-z]+)", reply_hdr)
        assert (
            m
        ), f"FAILED -> BCF's 200 OK has no ;tag= on its To header, got: {reply_hdr!r}"
        to_header_tag = m.group(1)

        bcf_custom_tag = extract_header_field_value_from_raw_body(
            "X-BCF-ToTag", reply_hdr
        )
        assert bcf_custom_tag == to_header_tag, (
            f"FAILED -> [to_tag] rendered differently within the same message: "
            f"To header tag={to_header_tag!r}, X-BCF-ToTag={bcf_custom_tag!r}"
        )

        assert bye_message, "NOT RUN -> OSP stub never sent the follow-up BYE"
        assert hasattr(
            bye_message, "sip"
        ), "FAILED -> captured BYE is not a SIP message"
        extracted_tag = extract_header_field_value_from_raw_body(
            "X-Extracted-ToTag", bye_message.sip.msg_hdr
        )
        assert extracted_tag == to_header_tag, (
            f"FAILED -> OSP's <ereg assign=\"to_tag\"/> did not capture BCF's real to-tag: "
            f"BCF sent {to_header_tag!r}, OSP's BYE echoed back {extracted_tag!r} -- "
            f"[to_tag]/${{to_tag}} is not correctly reflecting the remote To tag"
        )

        return "PASSED"
    except AssertionError as e:
        return str(e)


def validate_srtp_stream(
    srtp_packet,
    expected_text: str,
    rx_key: str,
    profile: str = "AES_CM_128_HMAC_SHA1_80",
) -> str:
    """
    Verifies GUIDE.md's "Standalone SRTP (SDES)" feature end to end, without
    trusting the framework's own output as ground truth: independently
    re-decrypts the captured packet using a freshly built SRTPContext (same
    key/profile the test scenario configured, but a completely separate
    libSRTP session object, not anything reused from the live stub process)
    and checks the result byte-for-byte -- proving BCF genuinely encrypted
    with the configured SRTP key, not merely sent plain RTP under a
    different XML tag.
    """
    try:
        assert (
            srtp_packet
        ), "NOT RUN -> BCF stub never sent the SRTP packet to OSP's listener"
        raw_hex = getattr(srtp_packet.udp, "payload", None)
        assert raw_hex, "FAILED -> captured packet has no UDP payload"
        raw = bytes.fromhex(str(raw_hex).replace(":", ""))
        assert (
            len(raw) >= 12
        ), f"FAILED -> packet too short to be RTP/SRTP ({len(raw)} bytes)"

        # SRTP (RFC 3711) never encrypts the RTP header itself, only the
        # payload (plus an appended auth tag) -- so the plain RTP header
        # parser must still succeed on the wire bytes as-is.
        header_only = parse_rtp_header(raw_hex)
        assert (
            header_only is not None
        ), "FAILED -> RTP header (the unencrypted part of SRTP) doesn't parse at all"

        assert expected_text.encode() not in raw, (
            "FAILED -> the plaintext payload is visible unencrypted in the captured packet -- "
            "SRTP protection was not actually applied"
        )

        try:
            context = SRTPContext(tx_key=None, rx_key=rx_key, profile=profile)
        except Exception as exc:
            return f"FAILED -> could not build an independent SRTP context to verify decryption: {exc}"

        try:
            decrypted = context.unprotect_rtp(raw)
        except Exception as exc:
            return (
                f"FAILED -> independent SRTP unprotect (libSRTP2, same key/profile the test "
                f"configured, but a separate session object) failed: {exc}"
            )
        finally:
            context.close()

        decrypted_header = parse_rtp_header(decrypted.hex())
        assert (
            decrypted_header is not None
        ), "FAILED -> decrypted packet is not a valid RTP packet"
        got_text = decrypted_header["payload"].decode("utf-8", errors="replace")
        assert (
            got_text == expected_text
        ), f"FAILED -> decrypted payload doesn't match: expected {expected_text!r}, got {got_text!r}"

        return "PASSED"
    except AssertionError as e:
        return str(e)


# Append this to the end of test_suite/tests/RT_001/checks.py.
# No new imports needed - only uses "re" and "extract_header_field_value_from_raw_body",
# both already imported at the top of checks.py.


def validate_yaml_scenario_send_receive(
    invite_message, bcf_reply_message, bye_message
) -> str:
    """
    Verifies GUIDE.md's "YAML Scenarios" feature end to end: both
    OSP_RT_001_yaml_send.yaml and BCF_RT_001_yaml_receive.yaml are
    hand-authored YAML step lists (no XML anywhere), reusing the same
    send / await+match+extract / vars:set / label+jump round trip already
    proven correct via XML in SIP_TOTAG_send_receive. This directly tests
    GUIDE.md's claim that "Both XML and YAML scenarios execute through the
    same Scenario Runner" - not by trusting that the run finished without an
    engine exception, but by independently re-deriving from the captured
    wire packets that every primitive the YAML files used actually did what
    it was asked to do:
      - OSP's "send" step rendered a custom header (X-RT001-Feature) -> proves
        the YAML message-render path works.
      - BCF's "assert" step didn't crash (a reply exists at all) and its own
        "respond" step rendered ${to_tag} identically in two places within
        the same message -> proves await/assert/respond all ran correctly.
      - OSP's "await"+"extract" captured BCF's real to-tag, and its
        "vars: set" step (the ${var}-only render path, distinct from the
        message-render path) correctly re-rendered it into the BYE -> proves
        the full round trip, not just isolated primitives.
    """
    try:
        assert invite_message, "NOT RUN -> OSP stub never sent the YAML-authored INVITE"
        assert hasattr(
            invite_message, "sip"
        ), "FAILED -> captured INVITE is not a SIP message"
        invite_hdr = invite_message.sip.msg_hdr
        feature_hdr = extract_header_field_value_from_raw_body(
            "X-RT001-Feature", invite_hdr
        )
        assert feature_hdr == "yaml-scenario", (
            f"FAILED -> OSP's YAML 'send' step did not render X-RT001-Feature correctly "
            f"(the YAML message-render path is broken), got: {feature_hdr!r}"
        )

        assert bcf_reply_message, (
            "NOT RUN -> BCF stub never replied (its YAML 'await' step timed out, or its "
            "'assert' step raised because the custom header didn't arrive - check BCF's log)"
        )
        assert hasattr(
            bcf_reply_message, "sip"
        ), "FAILED -> captured reply is not a SIP message"
        reply_hdr = bcf_reply_message.sip.msg_hdr

        m = re.search(r"To:.*?;tag=([0-9A-Za-z]+)", reply_hdr)
        assert (
            m
        ), f"FAILED -> BCF's 200 OK has no ;tag= on its To header, got: {reply_hdr!r}"
        to_header_tag = m.group(1)

        bcf_custom_tag = extract_header_field_value_from_raw_body(
            "X-BCF-Yaml-ToTag", reply_hdr
        )
        assert bcf_custom_tag == to_header_tag, (
            f"FAILED -> BCF's YAML 'respond' step rendered ${{to_tag}} differently within the "
            f"same message: To header tag={to_header_tag!r}, X-BCF-Yaml-ToTag={bcf_custom_tag!r}"
        )

        assert bye_message, (
            "NOT RUN -> OSP stub never sent the follow-up BYE (its YAML 'await'+'extract' or "
            "'vars: set' step likely failed - the jump/label tripwire may also have fired, "
            "check OSP's log for an AssertionError on the unreachable_dead_end step)"
        )
        assert hasattr(
            bye_message, "sip"
        ), "FAILED -> captured BYE is not a SIP message"
        extracted_tag = extract_header_field_value_from_raw_body(
            "X-Extracted-Yaml-ToTag", bye_message.sip.msg_hdr
        )
        assert extracted_tag == to_header_tag, (
            f"FAILED -> OSP's YAML 'await'+'extract' did not capture BCF's real to-tag, or its "
            f"'vars: set' (${{var}}-only render) step did not re-render it correctly: "
            f"BCF sent {to_header_tag!r}, OSP's BYE echoed back {extracted_tag!r}"
        )

        return "PASSED"
    except AssertionError as e:
        return str(e)
