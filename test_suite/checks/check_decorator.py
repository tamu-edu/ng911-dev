from collections.abc import Callable
from typing import Any


def register_check(check_id: str) -> Callable:
    """
    Mark a validator as available for declarative tests.

    Registration metadata is collected by CheckRegistry
    during automatic module discovery.
    """

    if not isinstance(check_id, str) or not check_id.strip():
        raise ValueError("Check ID must be a nonempty string")

    def decorator(function: Callable[..., Any]) -> Callable[..., Any]:
        if not callable(function):
            raise TypeError("Check validator must be callable")

        registered_ids = getattr(
            function,
            "__declarative_check_ids__",
            (),
        )

        if check_id in registered_ids:
            raise ValueError(
                f"Check '{check_id}' is already registered "
                f"for '{function.__name__}'"
            )

        setattr(
            function,
            "__declarative_check_ids__",
            (*registered_ids, check_id),
        )

        return function

    return decorator
