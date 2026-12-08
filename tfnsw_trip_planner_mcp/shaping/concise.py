"""Concise, allowlisted forms of departures, alerts and nearby locations."""

from __future__ import annotations

from typing import Any

from ..serialization import to_jsonable
from .common import chainable_id

# find_nearby draw classes whose `description` is a stop ID that get_departures
# accepts — verified live: platform 2000328 returned Central Platform 8's board.
_NEARBY_STOP_CLASSES = frozenset({"StopPoint", "StopArea"})


def departure_payload(event: Any) -> Any:
    """An allowlisted departure: when it leaves, and what it is.

    A full `StopEvent` repeats the stop's whole `Location` — coordinates, the
    raw `properties` bag — on every departure, although the caller already
    asked for that stop by ID, and carries `onwards_locations`, which only a
    carriage-occupancy display would use. Field names follow the library so the
    concise form is a strict subset of `concise=False`.
    """
    transport = getattr(event, "transportation", None)
    if transport is None:
        # Not a StopEvent. Serializing must never be the thing that fails a
        # call, so anything unexpected passes through.
        return to_jsonable(event)
    return {
        "departure_planned": to_jsonable(getattr(event, "departure_planned", None)),
        "departure_estimated": to_jsonable(getattr(event, "departure_estimated", None)),
        "transportation": {
            "name": getattr(transport, "name", ""),
            "number": getattr(transport, "number", ""),
        },
    }


def _names(items: list[Any], *keys: str) -> list[str]:
    """The first non-empty of *keys* from each raw dict, deduplicated in order."""
    names = (
        next((name for key in keys if (name := item.get(key))), "")
        for item in items
        if isinstance(item, dict)
    )
    return [name for name in dict.fromkeys(names) if name]


def alert_payload(alert: Any) -> Any:
    """An allowlisted alert: what it says, and which lines and stops it hits.

    `affected_lines` was over 90% of a real response. Each line is a whole
    object — operator, product, destination, description — and trip-level
    alerts ("Running late", "Cancelled") embed the trip's full timetable too.
    One Central alert listed 163 line objects for 112 distinct lines, which made
    a single-stop fetch (56.7 KB) larger than a network-wide one. The line
    numbers and stop names are all a model reads from that.
    """
    lines = getattr(alert, "affected_lines", None)
    if lines is None:
        # Not a ServiceAlert. Serializing must never be the thing that fails a
        # call, so anything unexpected passes through.
        return to_jsonable(alert)
    return {
        "subtitle": getattr(alert, "subtitle", ""),
        "url": getattr(alert, "url", ""),
        "last_modification": to_jsonable(getattr(alert, "last_modification", None)),
        # The bus `number` is the route ("333"); a line with none is named instead.
        "affected_lines": _names(lines, "number", "name"),
        "affected_stops": _names(getattr(alert, "affected_stops", None) or [], "name"),
    }


def nearby_payload(location: Any) -> Any:
    """An allowlisted nearby location: what it is and how far away.

    A full `Location` here carries placeholder match fields (`match_quality: 0`,
    `is_best: false`), empty street fields, and the distance a second time in
    the raw `properties` bag — 85% of a real response.

    The allowlist cannot simply be the named fields, though. Measured at
    Central, `type` was "unknown" on all 497 results and 359 of them had no
    name; what each one is lives only in `GIS_DRAW_CLASS` ("Bench", "EntryExit",
    "StopPoint", ...), so that is reported as `kind`. Likewise every `id` was a
    composite `coord:...` blob, and a stop's real ID is in `description`.
    """
    if not hasattr(location, "distance"):
        # Not a Location. Serializing must never be the thing that fails a call,
        # so anything unexpected passes through.
        return to_jsonable(location)
    properties = getattr(location, "properties", None) or {}
    payload: dict[str, Any] = {}
    name = getattr(location, "name", "")
    if name:
        payload["name"] = name
    payload["kind"] = properties.get("GIS_DRAW_CLASS") or to_jsonable(
        getattr(location, "type", None)
    )
    payload["distance"] = location.distance

    # Kept so a model can chain straight into get_departures. Only a stop's
    # `description` is its ID: on an EntryExit it is the exit number.
    if location_id := chainable_id(getattr(location, "id", "")):
        payload["id"] = location_id
    elif properties.get("GIS_DRAW_CLASS") in _NEARBY_STOP_CLASSES:
        description = properties.get("description", "")
        if description.isdigit():
            payload["id"] = description
    return payload
