from services.config.types.run_config import MessageFilter, RunVariation
from services.config.config_enum import FilterMessageType
from services.pcap_service import FilterConfig
from services.config.types.lab_config import LabConfig
from services.config.errors.wrong_configuration_error import WrongConfigurationError
from services.aux_services.aux_services import (
    get_first_message_matching_filter,
    get_messages,
)
from enums import PacketTypeEnum, SIPMethodEnum
from services.test_services.test_assessment_service import TestCheck
from tests.RT_001.checks import (
    validate_method_sent,
    validate_custom_header_present,
    validate_content_length_and_body,
    validate_sdp_body_present,
    validate_message_matching,
    validate_optional_timeout_did_not_block,
    validate_sip_vars_rendered,
    validate_multipart_body_present,
    validate_retransmission_occurred,
    validate_pause_delayed_send,
    validate_goto_skipped_step,
    validate_rtp_plain_echo,
    validate_rtp_text_stream,
    validate_rtp_proxy_forward,
    validate_rtp_audio_stream,
    validate_to_tag_rendered,
    validate_srtp_stream,
    validate_yaml_scenario_send_receive,
)

SRTP_TEST_KEY = "SqiWFAuLRKGP2a4E72dD1PuarzPIkksD8plGFRbs"
SRTP_TEST_PROFILE = "AES_CM_128_HMAC_SHA1_80"

RTP_AUDIO_FIXTURE_WAV = "test_suite/test_files/audio/rt001_test_tone.wav"


def get_filter_parameters(
    lab_config: LabConfig, filtering_options: list[MessageFilter], variation
) -> tuple[str, str, str]:
    stimulus = None
    for message in filtering_options or []:
        if message.message_type == FilterMessageType.STIMULUS:
            stimulus = message
            break
    if not stimulus:
        raise WrongConfigurationError(
            "RT_001: 'stimulus' filtering_options entry is required"
        )
    if not stimulus.sip_method:
        raise WrongConfigurationError(
            "RT_001: 'stimulus' filtering_options entry is missing 'sip_method'"
        )
    stimulus_src_ip = None
    stimulus_dst_ip = None
    for entity in lab_config.entities:
        for interface in entity.interfaces:
            if interface.name == stimulus.src_interface:
                stimulus_src_ip = interface.ip
            elif interface.name == stimulus.dst_interface:
                stimulus_dst_ip = interface.ip
    if stimulus_src_ip is None or stimulus_dst_ip is None:
        raise WrongConfigurationError(
            "RT_001: LabConfig is missing IPs for the stimulus filtering interfaces"
        )
    return stimulus_src_ip, stimulus_dst_ip, stimulus.sip_method


def get_test_names() -> list:
    return [
        "Stub server regression: OSP stub sends SIP message",
        "Stub server regression: custom SIP header present",
        "Stub server regression: Content-Length matches body length",
        "Stub server regression: SDP body present",
        "Stub server regression: ereg/assign message matching",
        "Stub server regression: optional receive timeout does not block run",
        "Stub server regression: built-in SIP vars rendered in headers",
        "Stub server regression: dialog identity stable across messages, cseq set via <Set>",
        "Stub server regression: peer_ip/peer_port populated from received message",
        "Stub server regression: ereg/assign message matching over TCP",
        "Stub server regression: multipart/mixed body present with correct parts",
        "Stub server regression: unanswered INVITE triggers automatic SIP retransmission",
        "Stub server regression: <pause> actually delays execution by the configured duration",
        "Stub server regression: <pause> actually delays execution by the configured duration (TCP)",
        "Stub server regression: <goto>/<label> genuinely skips the step between them",
        "Stub server regression: OSP stub sends custom header consumed by BCF's <operate> (TCP)",
        "Stub server regression: <operate method_name=...> genuinely populated and rendered a scenario variable (TCP)",
        "Stub server regression: OSP stub sends custom header consumed by BCF's <operate> (UDP)",
        "Stub server regression: <operate method_name=...> genuinely populated and rendered a scenario variable (UDP)",
        "Stub server regression: <goto> should honor a false condition and NOT skip the step (documented feature — expect FAILED, proves conditional goto doesn't exist)",
        "Stub server regression: plain RTP listener receives an injected packet and echoes it back unmodified",
        "Stub server regression: RTP Text (RFC 4103) stream renders payload_type/ts_step/text correctly across split packets",
        "Stub server regression: RTP Proxy forwards a packet to its configured destination unmodified",
        "Stub server regression: RTP Audio (PCMU) streams the fixture WAV correctly encoded, framed and unmodified in transit",
        "Stub server regression: RTP Audio (PCMA) streams the fixture WAV correctly encoded, framed and unmodified in transit",
        "Stub server regression: to_tag (remote To tag) captured via <ereg> and correctly re-rendered afterward",
        "Stub server regression: Standalone SRTP (SDES) packet independently decrypts to the expected plaintext",
        "Stub server regression: YAML Scenarios (send/await-extract/vars-set/label-jump) execute through the same Scenario Runner as XML",
    ]


def get_test_parameters(pcap_service, lab_config, filtering_options, variation):
    stimulus_src_ip, stimulus_dst_ip, sip_method = get_filter_parameters(
        lab_config, filtering_options, variation
    )
    try:
        method_filter = [SIPMethodEnum(sip_method)]
    except ValueError:
        method_filter = [sip_method]
    stimulus_message = get_first_message_matching_filter(
        pcap_service,
        FilterConfig(
            packet_type=PacketTypeEnum.SIP,
            src_ip=stimulus_src_ip,
            dst_ip=stimulus_dst_ip,
            message_method=method_filter,
        ),
    )
    reply_message = None
    if variation.name in (
        "SIP_MATCH_send_receive",
        "SIP_MATCH_TCP_send_receive",
        "SIP_VARS_send_receive",
        "SIP_OPERATE_send_receive",
        "SIP_OPERATE_UDP_send_receive",
    ):
        reply_message = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                message_method=[SIPMethodEnum.MESSAGE],
            ),
        )
    second_message = None
    if variation.name == "SIP_VARS_send_receive":
        second_message = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                message_method=[SIPMethodEnum.BYE],
            ),
        )
    retransmission_messages = None
    if variation.name == "SIP_RETRANS_send_receive":
        retransmission_messages = get_messages(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                message_method=method_filter,
            ),
        )
    pause_messages = None
    if variation.name in ("SIP_PAUSE_send_receive", "SIP_PAUSE_TCP_send_receive"):
        pause_messages = get_messages(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                message_method=method_filter,
            ),
        )
    goto_messages = None
    if variation.name in ("SIP_GOTO_send_receive", "SIP_GOTO_COND_send_receive"):
        goto_messages = get_messages(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                message_method=method_filter,
            ),
        )

    # --- RTP (plain): BCF injects one packet into OSP's echo=true listener ---
    rtp_plain_injected = None
    rtp_plain_echoed = None
    if variation.name == "RTP_PLAIN_send_receive":
        rtp_plain_injected = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                dst_port=16000,
            ),
        )
        if rtp_plain_injected:
            rtp_plain_echoed = get_first_message_matching_filter(
                pcap_service,
                FilterConfig(
                    packet_type=PacketTypeEnum.UDP,
                    src_ip=stimulus_src_ip,
                    dst_ip=stimulus_dst_ip,
                    after_timestamp=float(rtp_plain_injected.sniff_timestamp),
                ),
            )

    # --- RTP Text: BCF streams "RTT" as 3 individual RFC 4103 packets to OSP ---
    rtp_text_packets = None
    if variation.name == "RTP_TEXT_send_receive":
        rtp_text_packets = get_messages(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                dst_port=16100,
            ),
        )

    # --- RTP Proxy: OSP injects into BCF's proxy ingress, proxy forwards back to OSP ---
    rtp_proxy_ingress = None
    rtp_proxy_egress = None
    if variation.name == "RTP_PROXY_send_receive":
        rtp_proxy_ingress = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                dst_port=17000,
            ),
        )
        rtp_proxy_egress = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                dst_port=17010,
            ),
        )

    # --- RTP Audio: BCF streams the fixture WAV as PCMU/PCMA to OSP ---
    rtp_audio_pcmu_packets = None
    if variation.name == "RTP_AUDIO_PCMU_send_receive":
        rtp_audio_pcmu_packets = get_messages(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                dst_port=18000,
            ),
        )
    rtp_audio_pcma_packets = None
    if variation.name == "RTP_AUDIO_PCMA_send_receive":
        rtp_audio_pcma_packets = get_messages(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                dst_port=18100,
            ),
        )

    # --- to_tag: BCF's dialog-establishing 200 OK, and OSP's follow-up BYE that
    # echoes back what its <ereg assign="to_tag"/> actually captured ---
    totag_bcf_reply = None
    totag_bye_message = None
    if variation.name == "SIP_TOTAG_send_receive":
        totag_bcf_reply = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                message_method=["OK"],
            ),
        )
        totag_bye_message = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                message_method=[SIPMethodEnum.BYE],
            ),
        )

    # --- Standalone SRTP: BCF injects one SRTP-protected packet into OSP's listener ---
    srtp_packet = None
    if variation.name == "SIP_SRTP_send_receive":
        srtp_packet = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.UDP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                dst_port=19000,
            ),
        )

    # --- YAML Scenarios: OSP and BCF authored directly as YAML step lists
    # (no XML anywhere), reusing the same to_tag send/await-extract/vars-set
    # round trip as SIP_TOTAG_send_receive to prove GUIDE.md's claim that
    # YAML executes through the identical Scenario Runner as XML ---
    yaml_bcf_reply = None
    yaml_bye_message = None
    if variation.name == "SIP_YAML_send_receive":
        yaml_bcf_reply = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_dst_ip,
                dst_ip=stimulus_src_ip,
                message_method=["OK"],
            ),
        )
        yaml_bye_message = get_first_message_matching_filter(
            pcap_service,
            FilterConfig(
                packet_type=PacketTypeEnum.SIP,
                src_ip=stimulus_src_ip,
                dst_ip=stimulus_dst_ip,
                message_method=[SIPMethodEnum.BYE],
            ),
        )

    return (
        stimulus_message,
        sip_method,
        reply_message,
        second_message,
        retransmission_messages,
        pause_messages,
        goto_messages,
        rtp_plain_injected,
        rtp_plain_echoed,
        rtp_text_packets,
        rtp_proxy_ingress,
        rtp_proxy_egress,
        rtp_audio_pcmu_packets,
        rtp_audio_pcma_packets,
        totag_bcf_reply,
        totag_bye_message,
        srtp_packet,
        yaml_bcf_reply,
        yaml_bye_message,
    )


def get_test_list(
    pcap_service, lab_config, filtering_options, variation: RunVariation
) -> list:
    stimulus_src_ip, stimulus_dst_ip, _ = get_filter_parameters(
        lab_config, filtering_options, variation
    )
    (
        stimulus_message,
        sip_method,
        reply_message,
        second_message,
        retransmission_messages,
        pause_messages,
        goto_messages,
        rtp_plain_injected,
        rtp_plain_echoed,
        rtp_text_packets,
        rtp_proxy_ingress,
        rtp_proxy_egress,
        rtp_audio_pcmu_packets,
        rtp_audio_pcma_packets,
        totag_bcf_reply,
        totag_bye_message,
        srtp_packet,
        yaml_bcf_reply,
        yaml_bye_message,
    ) = get_test_parameters(pcap_service, lab_config, filtering_options, variation)
    tests = [
        TestCheck(
            test_name="Stub server regression: OSP stub sends SIP message",
            test_method=validate_method_sent,
            test_params={
                "stimulus_message": stimulus_message,
                "expected_method": sip_method,
            },
        )
    ]

    if variation.name == "SIP_CUSTOM_HEADER_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: custom SIP header present",
                test_method=validate_custom_header_present,
                test_params={
                    "stimulus_message": stimulus_message,
                    "header_name": "X-RT001-Test",
                    "expected_value": "hello-world",
                },
            )
        )
    elif variation.name == "SIP_BODY_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: Content-Length matches body length",
                test_method=validate_content_length_and_body,
                test_params={
                    "stimulus_message": stimulus_message,
                    "expected_body": "RT001-body-payload-0123456789",
                },
            )
        )
    elif variation.name == "SIP_SDP_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: SDP body present",
                test_method=validate_sdp_body_present,
                test_params={
                    "stimulus_message": stimulus_message,
                    "expected_media": "m=audio",
                },
            )
        )
    elif variation.name == "SIP_MATCH_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: ereg/assign message matching",
                test_method=validate_message_matching,
                test_params={
                    "stimulus_message": stimulus_message,
                    "reply_message": reply_message,
                },
            )
        )
    elif variation.name == "SIP_TIMEOUT_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: optional receive timeout does not block run",
                test_method=validate_optional_timeout_did_not_block,
                test_params={"stimulus_message": stimulus_message},
            )
        )
    elif variation.name == "SIP_VARS_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: built-in SIP vars rendered in headers",
                test_method=validate_sip_vars_rendered,
                test_params={
                    "stimulus_message": stimulus_message,
                    "expected_local_ip": stimulus_src_ip,
                    "expected_local_port": "5060",
                    "expected_remote_ip": stimulus_dst_ip,
                    "expected_remote_port": "5060",
                },
            )
        )
    elif variation.name == "SIP_MULTIPART_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: multipart/mixed body present with correct parts",
                test_method=validate_multipart_body_present,
                test_params={
                    "stimulus_message": stimulus_message,
                    "expected_parts": [
                        {
                            "content_type": "text/plain",
                            "body_contains": "RT001-multipart-part-one",
                        },
                        {"content_type": "application/sdp", "body_contains": "m=audio"},
                    ],
                },
            )
        )
    elif variation.name == "SIP_MATCH_TCP_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: ereg/assign message matching over TCP",
                test_method=validate_message_matching,
                test_params={
                    "stimulus_message": stimulus_message,
                    "reply_message": reply_message,
                },
            )
        )
    elif variation.name == "SIP_RETRANS_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: unanswered INVITE triggers automatic SIP retransmission",
                test_method=validate_retransmission_occurred,
                test_params={
                    "matching_messages": retransmission_messages,
                    "expected_min_count": 2,
                },
            )
        )
    elif variation.name == "SIP_PAUSE_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: <pause> actually delays execution by the configured duration",
                test_method=validate_pause_delayed_send,
                test_params={
                    "matching_messages": pause_messages,
                    "expected_pause_seconds": 7.0,
                    "tolerance_seconds": 1.0,
                },
            )
        )
    elif variation.name == "SIP_PAUSE_TCP_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: <pause> actually delays execution by the configured duration (TCP)",
                test_method=validate_pause_delayed_send,
                test_params={
                    "matching_messages": pause_messages,
                    "expected_pause_seconds": 7.0,
                    "tolerance_seconds": 1.0,
                },
            )
        )
    elif variation.name == "SIP_GOTO_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: <goto>/<label> genuinely skips the step between them",
                test_method=validate_goto_skipped_step,
                test_params={
                    "matching_messages": goto_messages,
                    "expected_cseq_sequence": ["1", "3"],
                    "forbidden_cseq_values": ["2"],
                },
            )
        )
    elif variation.name == "SIP_OPERATE_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: OSP stub sends custom header consumed by BCF's <operate> (TCP)",
                test_method=validate_custom_header_present,
                test_params={
                    "stimulus_message": stimulus_message,
                    "header_name": "X-RT001-Test",
                    "expected_value": "hello-world",
                },
            )
        )
        tests.append(
            TestCheck(
                test_name="Stub server regression: <operate method_name=...> genuinely populated and rendered a scenario variable (TCP)",
                test_method=validate_custom_header_present,
                test_params={
                    "stimulus_message": reply_message,
                    "header_name": "X-Echoed-Header",
                    "expected_value": "hello-world",
                },
            )
        )
    elif variation.name == "SIP_OPERATE_UDP_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: OSP stub sends custom header consumed by BCF's <operate> (UDP)",
                test_method=validate_custom_header_present,
                test_params={
                    "stimulus_message": stimulus_message,
                    "header_name": "X-RT001-Test",
                    "expected_value": "hello-world",
                },
            )
        )
        tests.append(
            TestCheck(
                test_name="Stub server regression: <operate method_name=...> genuinely populated and rendered a scenario variable (UDP)",
                test_method=validate_custom_header_present,
                test_params={
                    "stimulus_message": reply_message,
                    "header_name": "X-Echoed-Header",
                    "expected_value": "hello-world",
                },
            )
        )
    elif variation.name == "SIP_GOTO_COND_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: <goto> should honor a false condition and NOT skip the step (documented feature — expect FAILED, proves conditional goto doesn't exist)",
                test_method=validate_goto_skipped_step,
                test_params={
                    "matching_messages": goto_messages,
                    "expected_cseq_sequence": ["1", "2", "3"],
                    "forbidden_cseq_values": [],
                },
            )
        )
    elif variation.name == "RTP_PLAIN_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: plain RTP listener receives an injected packet and echoes it back unmodified",
                test_method=validate_rtp_plain_echo,
                test_params={
                    "injected_packet": rtp_plain_injected,
                    "echoed_packet": rtp_plain_echoed,
                },
            )
        )
    elif variation.name == "RTP_TEXT_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: RTP Text (RFC 4103) stream renders payload_type/ts_step/text correctly across split packets",
                test_method=validate_rtp_text_stream,
                test_params={
                    "text_packets": rtp_text_packets,
                    "expected_text": "RTT",
                    "expected_payload_type": 100,
                    "expected_ts_step": 160,
                },
            )
        )
    elif variation.name == "RTP_PROXY_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: RTP Proxy forwards a packet to its configured destination unmodified",
                test_method=validate_rtp_proxy_forward,
                test_params={
                    "ingress_packet": rtp_proxy_ingress,
                    "egress_packet": rtp_proxy_egress,
                },
            )
        )
    elif variation.name == "RTP_AUDIO_PCMU_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: RTP Audio (PCMU) streams the fixture WAV correctly encoded, framed and unmodified in transit",
                test_method=validate_rtp_audio_stream,
                test_params={
                    "audio_packets": rtp_audio_pcmu_packets,
                    "wav_path": RTP_AUDIO_FIXTURE_WAV,
                    "codec": "pcmu",
                    "expected_ssrc": 555001,
                },
            )
        )
    elif variation.name == "RTP_AUDIO_PCMA_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: RTP Audio (PCMA) streams the fixture WAV correctly encoded, framed and unmodified in transit",
                test_method=validate_rtp_audio_stream,
                test_params={
                    "audio_packets": rtp_audio_pcma_packets,
                    "wav_path": RTP_AUDIO_FIXTURE_WAV,
                    "codec": "pcma",
                    "expected_ssrc": 555002,
                },
            )
        )
    elif variation.name == "SIP_TOTAG_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: to_tag (remote To tag) captured via <ereg> and correctly re-rendered afterward",
                test_method=validate_to_tag_rendered,
                test_params={
                    "bcf_reply_message": totag_bcf_reply,
                    "bye_message": totag_bye_message,
                },
            )
        )
    elif variation.name == "SIP_SRTP_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: Standalone SRTP (SDES) packet independently decrypts to the expected plaintext",
                test_method=validate_srtp_stream,
                test_params={
                    "srtp_packet": srtp_packet,
                    "expected_text": "RT001-SRTP-PING",
                    "rx_key": SRTP_TEST_KEY,
                    "profile": SRTP_TEST_PROFILE,
                },
            )
        )
    elif variation.name == "SIP_YAML_send_receive":
        tests.append(
            TestCheck(
                test_name="Stub server regression: YAML Scenarios (send/await-extract/vars-set/label-jump) execute through the same Scenario Runner as XML",
                test_method=validate_yaml_scenario_send_receive,
                test_params={
                    "invite_message": stimulus_message,
                    "bcf_reply_message": yaml_bcf_reply,
                    "bye_message": yaml_bye_message,
                },
            )
        )

    return tests
