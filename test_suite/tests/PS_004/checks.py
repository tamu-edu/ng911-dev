from json import JSONDecodeError

from test_suite.services.aux_services.message_services import (
    extract_json_data_from_http,
    validate_policy_array_elements,
)


def validate_policy_store_response_body(**response_data: dict[str:str]):
    """
    Validation of policyStore response body for 200 response code.
    Expected data in body:
     *'PolicyArray' with 'count', 'totalCount' and 'policies' members
     *'count' has integer value with number of items in 'policies'
     *'totalCount' has integer value
     *'policies' is array with JWS elements.
    """
    if not response_data["response"]:
        return "FAILED-> Output message is not found"
    if response_data["response"].http.response_code != "200":
        return "FAILED-> Response code is not 200"
    try:
        policy_store_data = extract_json_data_from_http(response_data["response"])
    except JSONDecodeError:
        return "FAILED ->'Invalid JSON response"

    if not validate_policy_array_elements(policy_store_data):
        return "FAILED ->'Invalid 'PolicyArray' content"

    return "PASSED"
