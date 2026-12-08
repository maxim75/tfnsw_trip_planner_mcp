"""The list envelope every list-returning tool answers with, and shared rules."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..serialization import to_jsonable


def capped(
    items: list[Any],
    max_results: int | None,
    key: str,
    payload: Callable[[Any], Any] = to_jsonable,
) -> dict[str, Any]:
    """Wrap a list result, truncating it to *max_results*.

    Every list-returning tool goes through here so they all answer with the same
    shape — `count` (the true total), `returned` (how many are included), and the
    items. Pass ``max_results=None`` for endpoints the upstream API already
    bounds; `returned` then equals `count`. *payload* serializes each included
    item, so a tool can pass an allowlisting function in place of the default
    full dump — and only the items that survive the cap are serialized.

    Some endpoints answer with far more than a caller can use: an unfiltered
    alert fetch returns every alert in NSW (~283, 1.3MB of JSON) and a 500m
    nearby search can return 600+ locations. Beyond flooding the model's
    context, an oversized reply breaks the transport outright — MCP sends the
    payload twice (as text content and as structured content) and clients cap a
    single SSE event at 1MiB, so a large reply is dropped mid-stream and the
    call fails with "SSE stream ended without a response".
    """
    if max_results is None:
        capped = items
    else:
        # Guard the slice rather than trusting the caller: items[:-1] would
        # return all-but-one, silently undoing the cap and re-breaking the
        # transport. The schema also enforces a minimum of 1, so this is the
        # second line of defence, not the only one.
        capped = items[: max(1, max_results)]
    return {"count": len(items), "returned": len(capped), key: [payload(item) for item in capped]}


def concise_capped(
    items: list[Any],
    max_results: int | None,
    key: str,
    concise: bool,
    concise_payload: Callable[[Any], Any],
) -> dict[str, Any]:
    """`capped`, serializing each item with *concise_payload* when *concise*.

    Reports `concise` back, as `detail` is for journeys, so a model can see the
    result was trimmed and ask again rather than conclude the data does not
    exist.
    """
    payload = concise_payload if concise else to_jsonable
    return {**capped(items, max_results, key, payload), "concise": concise}


def chainable_id(value: str) -> str | None:
    """*value* if it is a plain stop ID that get_departures and get_alerts accept.

    Addresses and coordinates resolve to composite IDs (`streetID:...`,
    `coord:...`) that those tools reject. Composite IDs are the ones with colons.
    """
    return value if value and ":" not in value else None
