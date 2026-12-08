"""Trip Planner API tools."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from tfnsw_trip_planner.models.enums import CyclingProfile

from ..args import CyclingProfileName, JourneyDetail, PositiveInt, check_endpoint, parse_when
from ..calls import call, run
from ..shaping.journeys import journeys_result

# Below this, a resolved place name is a guess rather than a match, and planning
# from it would answer a question nobody asked. TfNSW's stop finder practically
# never returns nothing — it returns its nearest guess with a score — so without
# a floor here, resolving names server-side would silently plan the wrong trip.
# Measured against the live API: real places score 250 (street addresses, which
# are uniformly 250) up to 996 (stations), while nonsense queries score 47-154
# ("Zzzqqxnowhere Placeton" resolves to "Iceton Pl, Yass" at 108). 200 sits in
# the empty band between the two, so it rejects guesses without rejecting the
# address lookups that matter most.
_MIN_MATCH_QUALITY = 200


def _resolve_place(client: Any, query: str) -> Any:
    """Resolve a place name to its best-matching location, or refuse to guess."""
    location = client.best_stop(query=query)
    if location is None:
        raise ToolError(
            f"Could not find anywhere matching {query!r}. Try a fuller name, "
            "e.g. include the suburb, or search with find_stop."
        )
    if getattr(location, "match_quality", 0) < _MIN_MATCH_QUALITY:
        raise ToolError(
            f"No confident match for {query!r} — the closest was "
            f"{location.name!r}, which looks wrong. Check the spelling, add "
            "the suburb, or call find_stop to see the candidates."
        )
    return location


async def plan_trip(
    ctx: Context,
    origin: str | None = None,
    destination: str | None = None,
    origin_id: str | None = None,
    destination_id: str | None = None,
    when: str | None = None,
    arrive_by: bool = False,
    origin_type: str = "any",
    destination_type: str = "any",
    realtime: bool = True,
    wheelchair: bool = False,
    detail: JourneyDetail = "summary",
    max_results: PositiveInt = 5,
) -> dict[str, Any]:
    """Plan a public transport journey between two places.

    Prefer passing plain place names as `origin` and `destination` — addresses,
    stations, suburbs and landmarks all work, and the server resolves them
    itself. You do NOT need to call find_stop or best_stop first; doing so costs
    two extra round trips for no benefit. Use `origin_id`/`destination_id` only
    when you already hold a stop ID from an earlier call.

    Args:
        origin: Place to depart from, e.g. "100 Harris Street Pyrmont" or
            "Circular Quay". Resolved server-side.
        destination: Place to arrive at, e.g. "32 Geelong Rd Engadine".
        origin_id: Stop ID to depart from. Alternative to `origin`, not both.
        destination_id: Stop ID to arrive at. Alternative to `destination`.
        when: Optional ISO 8601 date/time, e.g. "2026-08-30T09:15". Without an
            offset this is Sydney local time. Defaults to now.
        arrive_by: Treat `when` as the desired arrival time instead of departure.
        origin_type: Kind of the origin ID. Leave as "any", which resolves stops,
            addresses and POIs alike; "stop" rejects address IDs with an error.
        destination_type: Kind of the destination ID. Leave as "any".
        realtime: Include live delay information.
        wheelchair: Return only wheelchair-accessible journeys.
        detail: How much to return per journey. "answer" gives only departure,
            arrival, duration, changes and the mode summary — use it for "when
            do I get there" and "how long does it take", which is most questions.
            "summary" (default) adds the legs, each with its times, route,
            platform and any alerts. "stops" adds intermediate stop names.
            "full" adds the map polyline and is very large — pair it with
            max_results=1 or 2 or the call may exceed the client's size limit.
        max_results: Maximum journeys to return.
    """
    check_endpoint(origin, origin_id, "origin")
    check_endpoint(destination, destination_id, "destination")
    parsed_when = parse_when(when)

    def work(client: Any) -> tuple[Any, dict[str, Any]]:
        resolved: dict[str, Any] = {}
        ends = {"origin": origin_id, "destination": destination_id}
        for label, query in (("origin", origin), ("destination", destination)):
            if not query:
                continue
            location = _resolve_place(client, query)
            ends[label] = location.id
            # Report what the name became: silently planning from the wrong
            # place is the failure a caller is least likely to notice.
            resolved[label] = {"id": location.id, "name": location.name}

        journeys = client.plan_trip(
            origin_id=ends["origin"],
            destination_id=ends["destination"],
            when=parsed_when,
            arrive_by=arrive_by,
            origin_type=origin_type,
            destination_type=destination_type,
            realtime=realtime,
            wheelchair=wheelchair,
        )
        return journeys, resolved

    journeys, resolved = await run(ctx, work)
    return {**journeys_result(journeys, max_results, detail), **resolved}


async def plan_trip_from_coordinate(
    latitude: float,
    longitude: float,
    destination_id: str,
    ctx: Context,
    when: str | None = None,
    arrive_by: bool = False,
    realtime: bool = True,
    wheelchair: bool = False,
    detail: JourneyDetail = "summary",
    max_results: PositiveInt = 5,
) -> dict[str, Any]:
    """Plan a journey starting from a GPS coordinate rather than a stop.

    Use this when the starting point is a user's current location or an
    arbitrary address, and only the destination is a known stop.

    Args:
        latitude: Starting latitude in decimal degrees, e.g. -33.8613.
        longitude: Starting longitude in decimal degrees, e.g. 151.2107.
        destination_id: Stop ID to arrive at.
        when: Optional ISO 8601 date/time; Sydney local time if no offset given.
        arrive_by: Treat `when` as the desired arrival time.
        realtime: Include live delay information.
        wheelchair: Return only wheelchair-accessible journeys.
        detail: How much to return per journey. "answer" gives only departure,
            arrival, duration, changes and the mode summary — use it for "when
            do I get there" and "how long does it take", which is most questions.
            "summary" (default) adds the legs, each with its times, route,
            platform and any alerts. "stops" adds intermediate stop names.
            "full" adds the map polyline and is very large — pair it with
            max_results=1 or 2 or the call may exceed the client's size limit.
        max_results: Maximum journeys to return.
    """
    journeys = await call(
        ctx,
        "plan_trip_from_coordinate",
        latitude=latitude,
        longitude=longitude,
        destination_id=destination_id,
        when=parse_when(when),
        arrive_by=arrive_by,
        realtime=realtime,
        wheelchair=wheelchair,
    )
    return journeys_result(journeys, max_results, detail)


async def plan_cycling_trip(
    origin_id: str,
    destination_id: str,
    ctx: Context,
    profile: CyclingProfileName = "MODERATE",
    when: str | None = None,
    bike_only: bool = True,
    max_time_minutes: int = 240,
    cycle_speed: int = 16,
    detail: JourneyDetail = "summary",
    max_results: PositiveInt = 5,
) -> dict[str, Any]:
    """Plan a cycling route, optionally combined with public transport.

    Args:
        origin_id: Stop ID to start from.
        destination_id: Stop ID to finish at.
        profile: Route preference — "EASIER" (gentler gradients and quieter
            roads), "MODERATE", or "MORE_DIRECT" (fastest, busier roads).
        when: Optional ISO 8601 date/time; Sydney local time if no offset given.
        bike_only: Cycle the whole way. Set false to allow mixed bike + transit.
        max_time_minutes: Reject routes longer than this.
        cycle_speed: Assumed cycling speed in km/h.
        detail: How much to return per journey. "answer" gives only departure,
            arrival, duration, changes and the mode summary — use it for "when
            do I get there" and "how long does it take", which is most questions.
            "summary" (default) adds the legs, each with its times, route,
            platform and any alerts. "stops" adds intermediate stop names.
            "full" adds the map polyline and is very large — pair it with
            max_results=1 or 2 or the call may exceed the client's size limit.
        max_results: Maximum journeys to return.
    """
    journeys = await call(
        ctx,
        "plan_cycling_trip",
        origin_id=origin_id,
        destination_id=destination_id,
        profile=CyclingProfile(profile),
        when=parse_when(when),
        bike_only=bike_only,
        max_time_minutes=max_time_minutes,
        cycle_speed=cycle_speed,
    )
    return journeys_result(journeys, max_results, detail)
