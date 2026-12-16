REQUIREMENTS_SCHEMA = {
    "RQ_RT_001": {
        "requirement_text": "Stub server regression harness must be able to launch two stub servers (OSP/BCF) over UDP and TCP and exchange SIP requests across the full scenario engine — the standard SIP method set, message-level features (headers, bodies, variables, templating, matching, timeouts), XML/YAML scenario control-flow, RTP media, and standalone SRTP — proving the stub-server framework itself works correctly.",
        "document_section": "N/A",
        "description": "Regression harness for the stub_server_service.py stack: launches two SIPp/YAML-driven stub servers (OSP/BCF) over UDP and TCP and exercises the full SIP scenario engine — the standard SIP method set (INVITE, ACK, BYE, CANCEL, REGISTER, OPTIONS, INFO, MESSAGE, NOTIFY, PRACK, REFER, UPDATE), message-level features (custom headers, SDP/multipart bodies, dynamic variables and templating, message matching, receive timeouts, automatic Content-Length), XML and YAML scenario execution (labels/goto, embedded Python <operate>), RTP media (plain RTP, RTP proxy, RTP audio PCMU/PCMA, RTP Text RFC 4103) and standalone SRTP (SDES). Not tied to a single NG911 spec requirement — it validates the stub-server framework itself, which every other NG911 conformance test depends on.",
        "test_id": "RT_001",
        "subtests": [],
    },
}
