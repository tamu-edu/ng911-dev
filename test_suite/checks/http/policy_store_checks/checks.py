from checks.check_decorator import register_check
from services.aux_services.json_services import (
    is_valid_fqdn,
    get_json,
    decode_base64url,
)
from services.aux_services.message_services import (
    validate_policy_array_elements,
)


@register_check("validate_device_fqdn_in_policy_request")
def validate_device_fqdn_in_policy_request(fqdn, expected_fqdn, device_descr) -> str:
    """
    Validate the FQDN extracted from a Policy Store request URI.
    """
    try:
        assert fqdn, (
            f"FAILED -> No FQDN found in Policy Store "
            f"request URI for {device_descr}"
        )
        assert is_valid_fqdn(fqdn), f"FAILED -> '{fqdn}' is not a valid FQDN"

        if expected_fqdn:
            assert fqdn == expected_fqdn, (
                f"FAILED -> Policy Store request URI FQDN for {device_descr} "
                f"does not match.\nExpected: {expected_fqdn},\nActual: {fqdn}"
            )

        return "PASSED"
    except AssertionError as e:
        return str(e)


@register_check("validate_policy_queue_name_requested")
def validate_policy_queue_name_requested(
    queue_name,
    policy_type,
    expected_policy_queue_name,
    iut_fqdn,
) -> str:
    """
    Validate the queue name extracted from a Policy Store request URI.
    """
    try:
        assert queue_name, (
            f"FAILED -> No 'policyQueueName' value found in ESRP's "
            f"{policy_type} request to Policy Store"
        )

        expected = f"policyQueueName={expected_policy_queue_name}@{iut_fqdn}"
        actual = f"policyQueueName={queue_name}@{iut_fqdn}"

        assert actual == expected, (
            f"FAILED -> 'policyQueueName' in ESRP's {policy_type} request "
            f"does not match.\nExpected: {expected},\nActual: {actual}"
        )

        return "PASSED"
    except AssertionError as e:
        return str(e)


@register_check("test_policy_array_elements_are_valid")
def test_policy_array_elements_are_valid(
    policy_store_data: dict,
) -> str:
    """
    Validate the PolicyArray format of a Policy Store response.
    """
    if not validate_policy_array_elements(policy_store_data):
        return "FAILED -> Invalid 'PolicyArray' content"

    return "PASSED"


@register_check("validate_route_action_in_policy_response")
def validate_route_action_in_policy_response(
    policy_store_data,
) -> str:
    """
    Validate that the policy response contains a RouteAction.
    """
    try:
        assert isinstance(
            policy_store_data, (dict, list)
        ), "FAILED -> Invalid JSON response from Policy Store"

        policy_array = (
            policy_store_data.get("PolicyArray", policy_store_data)
            if isinstance(policy_store_data, dict)
            else policy_store_data
        )

        policy_elements = (
            policy_array if isinstance(policy_array, list) else [policy_array]
        )

        policies = []

        for policy_element in policy_elements:
            if not isinstance(policy_element, dict):
                continue

            element_policies = policy_element.get("policies") or []

            if isinstance(element_policies, list):
                policies.extend(element_policies)

        assert policies, "FAILED -> No policies found in PolicyArray"

        for policy in policies:
            try:
                policy_json = get_json(policy)
                payload = (
                    decode_base64url(policy_json.get("payload"))
                    if isinstance(policy_json, dict)
                    else None
                )
            except (TypeError, ValueError, AttributeError):
                continue

            if payload and "routeaction" in payload.lower():
                return "PASSED"

        return "FAILED -> No RouteAction found in " "NormalNextHopRoutePolicy rule set"

    except AssertionError as e:
        return str(e)
