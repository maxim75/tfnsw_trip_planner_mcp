"""Journeys rebuilt for a model: the answer first, then allowlisted legs."""

from __future__ import annotations

import functools
from typing import Any

from ..args import JourneyDetail
from ..serialization import to_jsonable
from .common import capped, chainable_id

# Modes that are not a service you board, so they never count as an interchange.
_NON_TRANSIT_MODES = frozenset({"WALK", "WALK_ALT", "CYCLE"})


# The upstream property bag repeats the platform under three keys. Read the
# first one that is present and drop the rest.
_PLATFORM_KEYS = ("platformName", "plannedPlatformName", "stoppingPointPlanned")


def _stop_name(stop: Any) -> str:
    """The most useful name for a stop.

    `disassembled_name` is the middle of three widths the API sends: on every one
    of 44 stops in a real response it was a strict substring of `name` (which
    prefixes the suburb) and a superset of the platform. Emitting one of the
    three loses nothing a passenger reads.
    """
    return getattr(stop, "disassembled_name", "") or getattr(stop, "name", "") or ""


def _add_time(payload: dict[str, Any], label: str, planned: Any, estimated: Any) -> None:
    """Record one time as the value that will actually happen, plus any delay.

    The API sends planned and estimated separately for both arrival and
    departure — four fields, of which half were null and 20 of the 22 non-null
    ones held byte-identical values. Emit the estimate (what you catch) and keep
    the schedule only when the two genuinely differ, i.e. when there is a delay
    worth reporting.
    """
    actual = estimated or planned
    if actual is None:
        return
    payload[label] = actual.isoformat()
    if estimated and planned and estimated != planned:
        payload[f"scheduled_{label}"] = planned.isoformat()


def _stop_payload(stop: Any) -> dict[str, Any] | None:
    """An allowlisted stop: what it is called, where, and when."""
    if stop is None:
        return None
    name = _stop_name(stop)
    payload: dict[str, Any] = {"name": name}

    # Kept so a model can chain straight into get_departures or get_alerts
    # without spending another find_stop call to re-resolve this stop — but only
    # when it is a real stop ID. An address resolves to a 129-byte composite
    # `streetID:...` blob that those tools do not accept, so echoing it once per
    # leg buys nothing.
    if stop_id := chainable_id(getattr(stop, "id", "")):
        payload["id"] = stop_id

    properties = getattr(stop, "properties", None) or {}
    for key in _PLATFORM_KEYS:
        platform = properties.get(key)
        # Only when the name does not already say it, which it usually does.
        if platform and platform not in name:
            payload["platform"] = platform
            break

    _add_time(
        payload,
        "departure",
        getattr(stop, "departure_planned", None),
        getattr(stop, "departure_estimated", None),
    )
    _add_time(
        payload,
        "arrival",
        getattr(stop, "arrival_planned", None),
        getattr(stop, "arrival_estimated", None),
    )
    return payload


def _mode_name(leg: Any) -> str:
    mode = getattr(getattr(leg, "transportation", None), "mode", None)
    return getattr(mode, "name", None) or str(mode)


def _leg_payload(leg: Any, detail: JourneyDetail) -> dict[str, Any]:
    """An allowlisted leg.

    Deliberately an allowlist. The old trimming was a blocklist — it dropped
    `coords` and `stop_sequence` and let everything else through, including the
    raw upstream `properties` bag (lift equipment heights, `AREA_NIVEAU_DIVA`,
    `areaGid`, `pbyb` and three copies of the platform name). On a real trip that
    passthrough was 28% of the payload and none of it is readable by a model.
    An allowlist cannot regress that way when TfNSW adds a field.
    """
    transport = getattr(leg, "transportation", None)
    payload: dict[str, Any] = {
        "mode": _mode_name(leg),
        "duration_min": round(getattr(leg, "duration", 0) / 60),
        "from": _stop_payload(getattr(leg, "origin", None)),
        "to": _stop_payload(getattr(leg, "destination", None)),
    }

    # Walking legs carry a Transport block of empty strings and -1 icon ids —
    # 209 bytes each of nothing. Omit a field rather than serialize its absence.
    number = getattr(transport, "number", "") or getattr(transport, "name", "")
    if number:
        payload["route"] = number
    towards = getattr(transport, "destination_name", "")
    if towards:
        payload["towards"] = towards
    if getattr(leg, "is_realtime", False):
        payload["realtime"] = True

    alerts = [
        subtitle
        for info in getattr(leg, "infos", None) or ()
        if (subtitle := getattr(info, "subtitle", ""))
    ]
    if alerts:
        # The subtitle is the whole alert as far as a model is concerned; the
        # affected_stops/affected_lines arrays behind it can run to hundreds of
        # ids that only a map would use.
        payload["alerts"] = alerts

    if detail in ("stops", "full"):
        # Names only. Embedding whole Stop objects here was 24% of a real
        # response and repeated the property bag once per intermediate stop.
        payload["stops"] = [_stop_name(stop) for stop in getattr(leg, "stop_sequence", None) or ()]
    if detail == "full":
        # [lat, lon] pairs rather than {"latitude": .., "longitude": ..}, which
        # is the same information for a third of the bytes.
        payload["coords"] = [
            [coord.latitude, coord.longitude] for coord in getattr(leg, "coords", None) or ()
        ]
    return payload


def _journey_payload(journey: Any, detail: JourneyDetail) -> Any:
    """A journey led by the answer, not by the raw data.

    `Journey` already computes departure, arrival, duration and a mode summary
    as properties, but `to_jsonable` walks `dataclasses.fields()` and so dropped
    every one of them. A model asking "when do I arrive" therefore had to
    reconstruct the answer by reading all of the legs. Now it is stated up front,
    and `detail="answer"` can drop the legs entirely.
    """
    legs = getattr(journey, "legs", None)
    if legs is None:
        # Not a Journey. Serializing is a presentation concern and must never be
        # the thing that fails a call, so anything unexpected passes through.
        return to_jsonable(journey)

    payload: dict[str, Any] = {}
    _add_time(payload, "departure", None, getattr(journey, "departure_time", None))
    _add_time(payload, "arrival", None, getattr(journey, "arrival_time", None))
    payload["duration_min"] = round(getattr(journey, "total_duration", 0) / 60)
    payload["changes"] = max(
        0, sum(1 for leg in legs if _mode_name(leg) not in _NON_TRANSIT_MODES) - 1
    )
    payload["via"] = getattr(journey, "summary", "")
    if detail != "answer":
        payload["legs"] = [_leg_payload(leg, detail) for leg in legs]
    return payload


def journeys_result(
    journeys: list[Any], max_results: int | None, detail: JourneyDetail
) -> dict[str, Any]:
    """Wrap journeys, rebuilt at the requested level of detail.

    Carries `detail` back to the caller so a model that wants the geometry can
    see the result was trimmed and ask again, rather than concluding the data
    does not exist.
    """
    result = capped(
        journeys, max_results, "journeys", functools.partial(_journey_payload, detail=detail)
    )
    # `detail` goes ahead of the list, where a model reads it before the journeys.
    payload = result.pop("journeys")
    return {**result, "detail": detail, "journeys": payload}
