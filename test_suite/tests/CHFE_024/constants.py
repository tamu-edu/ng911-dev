VARIATIONS = {
    "Route_call_to_correct_responder": 1,
    "Route_misrouted_call_to_correct_CHFE": 2,
}

NO_STIMULUS_NOT_RUN = (
    "NOT RUN -> No stimulus message found (SIP INVITE from ESRP to CHFE)"
)

FAILED_NO_LOST_POST = (
    "FAILED -> No HTTP POST with LoST request from CHFE to ECRF-LVF found"
)
FAILED_NO_LOST_XML = "FAILED -> No XML body found in HTTP POST from CHFE to ECRF-LVF"
NOT_RUN_NO_ECRF_RESPONSE = (
    "NOT RUN -> No HTTP response from ECRF-LVF to HTTP POST from CHFE found"
)
FAILED_NO_REFER = (
    "FAILED -> No SIP REFER from CHFE to ESRP found after HTTP response from ECRF-LVF"
)

SIP_URI_SCHEMES = ("sip:", "sips:")

SERVICE_URN_POLICE = "urn:emergency:service:responder.police"
SERVICE_URN_SOS = "urn:service:sos"

# Location entered manually on CHFE while transferring (Variation 2), [lat, lon]
MANUAL_LOCATION_POS = [40.71587254183402, -73.99083413725719]

# Max difference per coordinate, in degrees (1e-6 deg is ~0.11 m)
LOCATION_POS_TOLERANCE = 1e-6
