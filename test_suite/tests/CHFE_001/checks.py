def verify_sip_subscribe(**response_data):
    try:
        subscribe_resp, ok_resp = response_data["response"]
    except ValueError:
        return "FAILED-> Missing SIP SUBSCRIBE/OK message"
    try:
        status_code = ok_resp.sip.status_code
        if status_code != "200":
            return "FAILED-> CHFE does not respond for SIP NOTIFY with status code 200"
    except AttributeError:
        return "FAILED-> No 200 OK status code found."
    try:
        subscribe_resp_to_header = str(subscribe_resp.sip.get("to"))
        if (
            response_data["geolocation"].removeprefix("<cid:").removesuffix(">")
            not in subscribe_resp_to_header
        ):
            return "FAILED-> Wrong Geolocation data"
    except AttributeError:
        return "FAILED-> correct SIP SUBSCRIBE message has not been found"

    if str(subscribe_resp.sip.get("event")) != "presence":
        return "FAILED-> Wrong Event data"
    if str(subscribe_resp.sip.get("accept")) != "application/pidf+xml":
        return "FAILED-> Wrong Accept data"
    return "PASSED"
