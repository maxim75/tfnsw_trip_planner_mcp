"""Stop Finder API tools."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context

from ..args import PositiveInt
from ..calls import call
from ..serialization import to_jsonable
from ..shaping.common import capped


async def find_stop(
    query: str,
    ctx: Context,
    location_type: str = "any",
    limit: PositiveInt = 10,
) -> dict[str, Any]:
    """Search for stops, stations, wharves, points of interest and addresses by name.

    Use this to turn a place name into the stop ID that the trip planning and
    departure tools require.

    Args:
        query: What to search for, e.g. "Circular Quay" or "Town Hall Station".
        location_type: Restrict results — "any", "stop", "platform", "poi",
            "address", "street" or "locality".
        limit: Ask the TfNSW API to return at most this many matches. Unlike
            max_results on the capped tools, this bounds the upstream query
            rather than truncating a fetched list, so `count` is exact.
    """
    locations = await call(
        ctx, "find_stop", query=query, location_type=location_type, max_results=limit
    )
    return capped(locations, None, "locations")


async def find_stop_by_id(stop_id: str, ctx: Context) -> dict[str, Any]:
    """Look up a single stop by its numeric TfNSW stop ID.

    Returns `{"location": null}` if no stop carries that ID.

    Args:
        stop_id: The stop ID, e.g. "10101331".
    """
    location = await call(ctx, "find_stop_by_id", stop_id=stop_id)
    return {"location": to_jsonable(location)}


async def best_stop(query: str, ctx: Context) -> dict[str, Any]:
    """Return only the single best-matching location for a name.

    A shortcut for find_stop when you just need one stop ID and do not want to
    weigh alternatives. Returns `{"location": null}` if nothing matches.

    Args:
        query: The place name to resolve, e.g. "Bondi Junction".
    """
    location = await call(ctx, "best_stop", query=query)
    return {"location": to_jsonable(location)}
