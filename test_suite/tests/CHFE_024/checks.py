import math
from typing import Optional

from tests.CHFE_024.constants import LOCATION_POS_TOLERANCE


def is_same_pos(actual: Optional[list[float]], expected: Optional[list[float]]) -> bool:
    """Coordinates match within LOCATION_POS_TOLERANCE degrees each."""
    return (
        actual is not None
        and expected is not None
        and len(actual) == len(expected)
        and all(
            math.isclose(a, e, rel_tol=0, abs_tol=LOCATION_POS_TOLERANCE)
            for a, e in zip(actual, expected)
        )
    )
