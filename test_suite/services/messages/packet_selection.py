from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from services.messages.packet_fields import get_packet_field

PACKET_SELECTORS = frozenset(
    {
        "first",
        "last",
        "earliest",
        "latest",
        "index",
    }
)


def validate_packet_selection(
    selector: str,
    index: int | None = None,
) -> None:
    """
    Validate a packet selection configuration.

    Index-based selection requires a non-negative,
    zero-based integer index.

    Other selectors do not accept an index.
    """
    if not isinstance(selector, str) or selector not in PACKET_SELECTORS:
        raise ValueError(f"Unsupported packet selector '{selector}'")

    if selector == "index":
        if type(index) is not int or index < 0:
            raise ValueError(
                "The 'index' selector requires " "a non-negative integer index"
            )

    elif index is not None:
        raise ValueError(f"Selector '{selector}' does not " "accept an index")


def select_packet(
    packets: Sequence[Any],
    selector: str = "first",
    index: int | None = None,
) -> Any | None:
    """
    Select one packet from an existing evidence collection.

    Collection-order selectors preserve the original order.

    Chronological selectors use normalized capture
    timestamps and ignore packets without valid timestamps.

    Equal timestamps retain the first occurrence.

    The original packet collection is never modified.
    """
    validate_packet_selection(
        selector,
        index,
    )

    if not packets:
        return None

    if selector == "first":
        return packets[0]

    if selector == "last":
        return packets[-1]

    if selector == "index":
        if index is not None and index < len(packets):
            return packets[index]

        return None

    selected_packet = None
    selected_timestamp: Decimal | None = None

    for packet in packets:
        timestamp = get_packet_field(
            packet,
            "packet.timestamp",
        )

        if not isinstance(timestamp, Decimal):
            continue

        if selected_timestamp is None:
            selected_packet = packet
            selected_timestamp = timestamp
            continue

        if (selector == "earliest" and timestamp < selected_timestamp) or (
            selector == "latest" and timestamp > selected_timestamp
        ):
            selected_packet = packet
            selected_timestamp = timestamp

    return selected_packet
