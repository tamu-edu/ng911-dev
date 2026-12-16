import json
from typing import Optional

from services.aux_services.aux_services import is_valid_http_https_url
from services.aux_services.message_services import normalize_string_for_comparison
from checks.check_decorator import register_check
from services.aux_services.xml_services import is_valid_xml

_UNSET = object()


def test_if_parameter_has_expected_value(
    parameter_name: str, parameter_value: str, expected_value: str
):
    """
    Test validating if parameter has expected value
    :param parameter_name: Name of parameter being tested
    :param parameter_value: Parameter value
    :param expected_value: Expected value of parameter
    """
    try:
        assert parameter_name, "FAILED -> parameter name not found"
        assert (
            parameter_value
        ), f"FAILED -> parameter value for {parameter_name} not found"
        assert (
            expected_value
        ), f"FAILED -> expected value for {parameter_name} not found"
        assert (
            expected_value in parameter_value
            or f"{expected_value.split(':')[0]}:None" in parameter_value
        ), f"FAILED -> expected value '{expected_value}' not found in {parameter_name}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_if_parameter_has_one_of_expected_values(
    parameter_name: set, parameter_value: str, expected_values: list
):
    """
    Test validating if parameter has one of expected values
    :param parameter_name: Name of parameter being tested
    :param parameter_value: Parameter value
    :param expected_values: Expected values as a list of string
    """
    try:
        assert parameter_name, "FAILED -> parameter name not found"
        assert (
            parameter_value
        ), f"FAILED -> parameter value for {parameter_name} not found"
        assert (
            expected_values
        ), f"FAILED -> expected values list for {parameter_name} not found"
        assert any(
            str(item) in str(parameter_value) for item in expected_values
        ), f"FAILED -> Some parameters are missing in expected values: {expected_values}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_if_url_is_valid(url: str):
    """
    Test validating if parameter is a valid URL
    :param url: URL string for test
    """
    try:
        assert url, "FAILED -> URL not found"
        assert is_valid_http_https_url(url), "FAILED -> incorrect URL"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def is_data_present(
    test_data,
    error="FAILED -> Data not found",
    precondition=_UNSET,
    precondition_error="Precondition is not met",
):
    """
    Asserts that the provided data is truthy.

    If precondition is supplied, it is validated first — if it is None the check
    returns FAILED immediately without evaluating test_data.
    If precondition is not supplied, no precondition check is performed.

    :param test_data: Data to validate for presence
    :param error: Error message if data is falsy
    :param precondition: Optional precondition value; must not be None when provided
    :param precondition_error: Error message if precondition is falsy

    """
    try:
        if precondition is not _UNSET:
            assert precondition is not None, f"NOT RUN -> {precondition_error}"
        assert test_data is not None, error
        assert test_data != [], error
        assert test_data != "", error
        assert test_data != {}, error
        assert test_data, error
        return "PASSED"
    except AssertionError as e:
        return str(e)


def is_data_absent(test_data, error="FAILED -> Unexpected data found"):
    """
    Asserts that the provided data is falsy - an inverse of 'is_data_present'.
    :param test_data: data expected to be absent
    :param error: error message if data is present
    :return: "PASSED" or an error message
    """
    try:
        assert not test_data, f"{error}\n{test_data}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def is_test_data_the_same(expected_data, actual_data, error=None):
    """
    Asserts that expected and actual data are equal in value and type.
    :param expected_data: The expected value to compare against
    :param actual_data: The actual value produced by the system under test
    :param error: Optional custom error message prefix on mismatch
    :raises AssertionError: If either value is falsy, types differ, or values are not equal
    """
    if not error:
        error = f"FAILED -> Data doesn't match.\n***Expected***:\n{expected_data}\n***Actual***:\n{actual_data}"
    else:
        error = f"FAILED -> {error}.\n ***Expected***:\n{expected_data}\n***Actual***:\n{actual_data}"
    try:
        assert expected_data is not None, "FAILED -> expected data cannot be None."
        assert actual_data is not None, "FAILED -> actual data cannot be None."
        assert isinstance(
            actual_data, type(expected_data)
        ), f"FAILED -> type mismatch.\n***Expected***:\n{type(expected_data)}\n***Actual***:\n{type(actual_data)}"
        assert actual_data == expected_data, error
        return "PASSED"
    except AssertionError as e:
        return str(e)


def verify_str_test_data_the_same_with_normalization_fallback(
    expected_data, actual_data, error=None
):
    """
    Asserts equality, trying an exact match first and falling back to a
    whitespace-normalized comparison (via normalize_string_for_comparison)
    if the exact match fails.

    :param expected_data: The expected value to compare against
    :param actual_data: The actual value produced by the system under test
    :param error: Optional custom error message prefix on mismatch
    """
    if expected_data == actual_data:
        return "PASSED"

    normalized_expected = normalize_string_for_comparison(expected_data)
    normalized_actual = normalize_string_for_comparison(actual_data)

    return is_test_data_the_same(normalized_expected, normalized_actual, error=error)


def check_each_element(check_method, collection, *args, element_attrs=None, **kwargs):
    """
    Runs the provided check method against every element of a collection.

    By default the element is passed as the first positional argument to
    check_method. If `element_attrs` is provided, per-element attributes are
    extracted and forwarded as keyword arguments instead — the element itself
    is NOT passed positionally. Any additional args/kwargs are forwarded
    unchanged on every iteration. Iteration stops at the first failing element
    and the failure is reported with its index (and key, when the collection
    is a mapping).

    :param check_method: A check function that returns "PASSED" on success or
        a string starting with "FAILED" / "NOT RUN" on failure
    :param collection: Iterable (list, tuple, set) or mapping whose elements
        will be validated
    :param element_attrs: Optional mapping of {kwarg_name: attribute_name}. When
        provided, for each element the named attributes are read via getattr
        and passed to check_method as the given kwargs
    :param args: Extra positional arguments forwarded to check_method
    :param kwargs: Extra keyword arguments forwarded to check_method
    """
    try:
        assert check_method is not None, "FAILED -> check method not provided"
        assert callable(check_method), "FAILED -> check method is not callable"
        assert collection is not None, "FAILED -> collection not provided"

        if isinstance(collection, dict):
            items = collection.items()
        else:
            items = enumerate(collection)

        checked = 0
        for index, element in items:
            checked += 1
            if element_attrs:
                element_kwargs = {
                    param: getattr(element, attr)
                    for param, attr in element_attrs.items()
                }
                result = check_method(*args, **element_kwargs, **kwargs)
            else:
                result = check_method(element, *args, **kwargs)
            assert (
                result == "PASSED"
            ), f"FAILED -> element at index {index} failed check: {result}"

        assert checked > 0, "FAILED -> collection is empty"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def verify_value_present_in_collection(actual_data, allowed_values, error=None) -> str:
    """
    Asserts that actual_data is present in the given collection of
    allowed values.

    :param actual_data: The value to check for membership.
    :param allowed_values: Iterable collection of allowed values.
    :param error: Optional custom error message prefix on mismatch.
    :raises AssertionError: If actual_data is falsy, allowed_values is
        not iterable, or actual_data is not found in allowed_values.
    """
    try:
        assert actual_data is not None, "FAILED -> actual data cannot be None."

        try:
            iter(allowed_values)
        except TypeError:
            raise AssertionError(
                f"FAILED -> 'allowed_values' is not iterable, got {type(allowed_values).__name__}."
            )

        if not error:
            error = (
                f"FAILED -> Value not in the list.\n"
                f"***Actual***:\n{actual_data!r}\n"
                f"***Allowed***:\n{allowed_values}"
            )
        assert actual_data in allowed_values, error

        return "PASSED"
    except AssertionError as e:
        return str(e)


def is_parameter_not_equal_to_expected_value(
    parameter_name: str, parameter_value: str, unexpected_value: str
):
    """
    Test validating if parameter doesn't have one of expected values
    :param parameter_name: Name of parameter being tested
    :param parameter_value: Parameter value
    :param unexpected_value: Unexpected values as a list of string
    """
    try:
        assert parameter_name, "FAILED -> parameter name not found"
        assert (
            parameter_value
        ), f"FAILED -> parameter value for {parameter_name} not found"
        assert (
            unexpected_value
        ), f"FAILED -> unexpected value for {parameter_name} not found"
        assert (
            str(unexpected_value).lower() not in str(parameter_value).lower()
        ), f"FAILED -> Unexpected value '{unexpected_value}' found in {parameter_name}"
        return "PASSED"
    except AssertionError as e:
        return str(e)


def test_if_message_exists(messages: list | None, min_count: int = 1) -> str:
    """
    Verify that the provided message collection contains
    at least min_count messages.

    None means evidence is unavailable (NOT RUN).
    An empty collection means no messages matched (FAILED).
    """

    if type(min_count) is not int or min_count < 1:
        raise ValueError("min_count must be a positive integer")

    try:
        assert messages is not None, "NOT RUN -> Message evidence is unavailable"

        assert (
            len(messages) >= min_count
        ), f"FAILED -> Expected at least {min_count} messages, found {len(messages)}"

        return "PASSED"

    except AssertionError as e:
        return str(e)


register_check("test_if_message_exists")(test_if_message_exists)
register_check("is_data_present")(is_data_present)
register_check("is_test_data_the_same")(is_test_data_the_same)
register_check("test_if_parameter_has_expected_value")(
    test_if_parameter_has_expected_value
)
register_check("test_if_parameter_has_one_of_expected_values")(
    test_if_parameter_has_one_of_expected_values
)


def validate_json_equality(
    expected_data: Optional[str],
    actual_data: Optional[str],
    error: Optional[str] = None,
) -> str:
    """
    Compares two JSON strings by content, ignoring formatting (whitespace, key order).
    :param expected_data: Expected JSON string
    :param actual_data: Actual JSON string
    :param error: Optional custom error message prefix on mismatch
    :return: "PASSED" or the failure reason
    """
    if expected_data is None:
        return "FAILED -> expected data cannot be None."
    if actual_data is None:
        return "FAILED -> actual data cannot be None."
    if not isinstance(expected_data, str) or not isinstance(actual_data, str):
        return (
            "FAILED -> JSON data must be strings.\n"
            f"***Expected***:\n{type(expected_data)}\n***Actual***:\n{type(actual_data)}"
        )

    try:
        expected_json = json.loads(expected_data)
    except ValueError as e:
        return f"FAILED -> expected data is not a valid JSON: {e}\n***Expected***:\n{expected_data}"
    try:
        actual_json = json.loads(actual_data)
    except ValueError as e:
        return f"FAILED -> actual data is not a valid JSON: {e}\n***Actual***:\n{actual_data}"

    if expected_json != actual_json:
        prefix = (
            f"FAILED -> {error}." if error else "FAILED -> JSON data doesn't match."
        )
        return (
            f"{prefix}\n***Expected***:\n{expected_data}\n***Actual***:\n{actual_data}"
        )

    return "PASSED"


@register_check("validate_xml_body")
def validate_xml_body(xml_body, message_descr=None) -> str:
    """
    Validate that the supplied XML body is well-formed.
    """
    descr = f"{message_descr} " if message_descr else ""

    try:
        assert xml_body, f"FAILED -> No XML body found in {descr}message"

        assert is_valid_xml(xml_body), f"FAILED -> {descr}XML body is malformed"

        return "PASSED"
    except AssertionError as e:
        return str(e)
