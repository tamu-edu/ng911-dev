VARIATIONS = {
    "Audio_media": 1,
    "Video_media": 2,
    "Text_media": 3,
}

NO_STIMULUS_NOT_RUN = "NOT RUN -> No SIP INVITE from ESRP to CHFE found."

FAILED_NO_INITIAL_CALL_OK = (
    "FAILED -> CHFE did not answer the initial SIP INVITE from ESRP with SIP 200 OK"
)
FAILED_NO_CONFERENCE_INVITE = (
    "FAILED -> CHFE did not send SIP INVITE to BRIDGE to establish the conference"
)
NOT_RUN_NO_BRIDGE_REDIRECT = (
    "NOT RUN -> No SIP 302 with 'Contact' header field from BRIDGE to SIP INVITE from CHFE, "
    "the conference is not established"
)
FAILED_NO_CONFERENCE_ID_INVITE = (
    "FAILED -> CHFE did not send SIP INVITE to BRIDGE after SIP 302 from BRIDGE"
)
FAILED_WRONG_CONFERENCE_URI = (
    "FAILED -> CHFE sent SIP INVITE after SIP 302 not to the conference URI from 'Contact' of SIP 302. "
    "Expected Request-URI: {expected}, actual: {actual}"
)
NOT_RUN_NO_BRIDGE_OK = (
    "NOT RUN -> No SIP 200 OK from BRIDGE to SIP INVITE to the conference URI, "
    "the conference is not established"
)
FAILED_NO_CONFERENCE_ACK = "FAILED -> CHFE did not send SIP ACK to SIP 200 OK from BRIDGE for SIP INVITE to the conference URI"
FAILED_NO_REFER = "FAILED -> CHFE did not send SIP REFER to BRIDGE after the conference was established"
FAILED_NO_SDP_MEDIA = (
    "FAILED -> No SDP media found in SIP 200 OK from CHFE to the initial SIP INVITE"
)
FAILED_NO_REPLACES = (
    "FAILED -> 'Refer-To' header field of SIP REFER has no embedded 'Replaces' header"
)
FAILED_NO_REPLACES_FROM_TAG = "FAILED -> 'Replaces' header embedded in 'Refer-To' of SIP REFER has no 'from-tag' param"
FAILED_NO_REPLACES_TO_TAG = "FAILED -> 'Replaces' header embedded in 'Refer-To' of SIP REFER has no 'to-tag' param"

FAILED_DUPLICATE_REPLACES_PARAMS = "FAILED -> 'Replaces' header embedded in 'Refer-To' of SIP REFER contains duplicate params: {params}"

SIP_URI_SCHEMES = ("sip:", "sips:")

FEATURE_TAG_AUDIO = "audio"
FEATURE_TAG_VIDEO = "video"
FEATURE_TAG_TEXT = "text"
