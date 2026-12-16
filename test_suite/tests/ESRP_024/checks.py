from checks.general.checks import is_test_data_the_same
from tests.ESRP_024.constants import MAX_FORWARDS_RANGE

NO_EXCHANGE_ERROR = "FAILED -> No SIP ACK exchange found"
NO_ACK_ERROR = (
    "FAILED -> No ESRP SIP ACK to Test System CHFE found after the final response"
)


def _with_label(error: str, label: str) -> str:
    return error.replace("FAILED -> ", f"FAILED -> [{label}] ", 1)


def _no_ack_error(exchange) -> str:
    return _with_label(NO_ACK_ERROR, exchange.label)


def check_ack_sent(exchanges: list) -> str:
    """Passes only if ESRP sent an ACK for every INVITE final response (initial and re-INVITE)"""
    for exchange in exchanges:
        if exchange.ack_message is None:
            return _no_ack_error(exchange)
    return "PASSED" if exchanges else NO_EXCHANGE_ERROR


def check_exchanges_the_same(exchanges: list, expected: str, actual: str) -> str:
    """
    Passes only if the `expected` and `actual` fields of every INVITE/ACK
    exchange are equal
    :param exchanges: list of AckExchange
    :param expected: name of the AckExchange field with the expected value
    :param actual: name of the AckExchange field with the actual value
    :return: 'PASSED' or 'FAILED -> ...'
    """
    for exchange in exchanges:
        if exchange.ack_message is None:
            return _no_ack_error(exchange)
        result = is_test_data_the_same(
            getattr(exchange, expected), getattr(exchange, actual)
        )
        if result != "PASSED":
            return _with_label(result, exchange.label)
    return "PASSED" if exchanges else NO_EXCHANGE_ERROR


def check_ack_new_branch(exchanges: list) -> str:
    """Passes only if the ACK Via branch is present and differs from the INVITE one"""
    for exchange in exchanges:
        if exchange.ack_message is None:
            return _no_ack_error(exchange)
        if not exchange.ack_branch or exchange.ack_branch == exchange.invite_branch:
            return _with_label(
                "FAILED -> SIP ACK Via does not contain a new branch parameter "
                "(missing or the same as in SIP INVITE)",
                exchange.label,
            )
    return "PASSED" if exchanges else NO_EXCHANGE_ERROR


def check_ack_cseq_method(exchanges: list) -> str:
    """Passes only if the CSeq method of every ACK is ACK"""
    for exchange in exchanges:
        if exchange.ack_message is None:
            return _no_ack_error(exchange)
        method = exchange.ack_cseq_method
        # the method may be a plain string or an enum member
        method = getattr(method, "value", method)
        result = is_test_data_the_same("ACK", method)
        if result != "PASSED":
            return _with_label(result, exchange.label)
    return "PASSED" if exchanges else NO_EXCHANGE_ERROR


def check_ack_max_forwards(exchanges: list) -> str:
    """Passes only if the ACK Max-Forwards is an integer within MAX_FORWARDS_RANGE"""
    low, high = MAX_FORWARDS_RANGE
    for exchange in exchanges:
        if exchange.ack_message is None:
            return _no_ack_error(exchange)
        try:
            value = int(exchange.ack_max_forwards)
        except (TypeError, ValueError):
            value = None
        if value is None or not low <= value <= high:
            return _with_label(
                "FAILED -> SIP ACK does not contain Max-Forwards header "
                f"with an integer value in range {low}-{high}",
                exchange.label,
            )
    return "PASSED" if exchanges else NO_EXCHANGE_ERROR
