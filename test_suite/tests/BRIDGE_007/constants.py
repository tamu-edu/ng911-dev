NOT_RUN = "NOT RUN -> No stimulus message found."
NOT_RUN_NO_REFER = "NOT RUN -> No SIP REFER from CHFE to BRIDGE found."
NOT_RUN_NO_REFER_TO = (
    "NOT RUN -> SIP REFER from CHFE has no 'Refer-To' header field URI, "
    "SIP INVITE Request-URI cannot be verified."
)
FAILED_NO_CHFE2_INVITE = (
    "FAILED -> BRIDGE did not send SIP INVITE to CHFE-2 after SIP REFER"
)
FAILED_NO_REFER_RESPONSE = "FAILED -> BRIDGE did not answer SIP REFER from CHFE"
NOT_RUN_NO_CHFE2_OK = (
    "NOT RUN -> No SIP 200 OK from CHFE-2 to the SIP INVITE sent by BRIDGE, "
    "final SIP NOTIFY cannot be verified."
)
FAILED_NO_FINAL_NOTIFY = (
    "FAILED -> BRIDGE did not send final SIP NOTIFY with 'Subscription-State: terminated' "
    "to CHFE after SIP 200 OK from CHFE-2 (SIP NOTIFY is missing or has another Subscription-State)"
)
SIPFRAG_OK = "200 OK"
REFER_EVENT = "refer"
SIPFRAG_CONTENT_TYPE = "message/sipfrag"
SIPFRAG_TRYING = "100 Trying"
SUBSCRIPTION_STATE_ACTIVE = "active"
SUBSCRIPTION_STATE_TERMINATED = "terminated"
