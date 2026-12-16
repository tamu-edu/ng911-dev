NOT_RUN_NO_STIMULUS = "NOT RUN -> No stimulus message found."
NOT_RUN_NO_ACK = "NOT RUN -> No BCF ACK message found."
NOT_RUN_NO_ANSWER_FROM_CHFE = "NOT RUN -> No SIP 200 OK from CHFE message found."
NOT_RUN_NO_SIP_BYE = "NOT RUN -> No SIP BYE from BCF message found."
NOT_RUN_NO_SIP_CANCEL = "NOT RUN -> No SIP CANCEL from BCF message found."
NOT_RUN_NO_BYE_OK = (
    "NOT RUN -> No Test System CHFE SIP 200 OK to SIP BYE sent by ESRP found"
)
NOT_RUN_NO_CANCEL_OK = (
    "NOT RUN -> No Test System CHFE SIP 200 OK to SIP CANCEL sent by ESRP found"
)
NOT_RUN_NO_BCF_SDP_ANSWER = (
    "NOT RUN -> No SDP answer in the Test System BCF SIP ACK found"
)

VARIATIONS = {
    "ACK_for_2xx": 1,
    "Late_offer": 2,
    "re_INVITE_and_BYE": 3,
    "CANCEL_ACK_for_487": 4,
    "Busy_ACK_for_486_and_600": 5,
}

# variation number -> status code of the final response of Test System CHFE
# to the SIP INVITE that ESRP has to ACK
EXPECTED_ANSWER_CODE = {
    1: 200,
    2: 200,
    3: 200,
    4: 487,
    5: 486,
}

# Variations where ACK belongs to a 2xx response (separate transaction)
VARIATIONS_ACK_FOR_2XX = {1, 2, 3}
# Variations where ACK belongs to a non-2xx response (INVITE client transaction)
VARIATIONS_ACK_FOR_NON_2XX = {4, 5}
# Variations with SIP BYE terminating the call
VARIATION_WITH_BYE = 3
# Variations with SIP CANCEL
VARIATIONS_WITH_CANCEL = {4}
# Variation with SDP answer in the ACK
VARIATION_LATE_OFFER = 2

# Valid range of the Max-Forwards header value (RFC 3261 8.1.1.4)
MAX_FORWARDS_RANGE = (0, 255)
