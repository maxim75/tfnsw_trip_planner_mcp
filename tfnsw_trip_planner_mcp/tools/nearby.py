"""Coordinate Request API tool."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context

from ..args import PositiveInt
from ..calls import call
from ..shaping.common import concise_capped
from ..shaping.concise import nearby_payload


async def find_nearby(
    latitude: float,
    longitude: float,
    ctx: Context,
    radius_m: int = 500,
    type_1: str = "GIS_POINT",
    draw_class: int | None = None,
    max_results: PositiveInt = 50,
    concise: bool = True,
) -> dict[str, Any]:
    """Find stops and points of interest near a GPS coordinate.

    Each result carries its distance in metres from the coordinate. A dense area
    can return hundreds of locations within 500m, so results are capped:
    `count` is the true total and `returned` is how many are included. Narrow
    `radius_m` rather than raising `max_results` to get more relevant results.

    Args:
        latitude: Latitude in decimal degrees, e.g. -33.8613.
        longitude: Longitude in decimal degrees, e.g. 151.2107.
        radius_m: Search radius in metres.
        type_1: TfNSW result category. "GIS_POINT" covers stops and POIs.
        draw_class: Optional TfNSW sub-category filter.
        max_results: Maximum locations to return.
        concise: Return each location's name (omitted when it has none), kind
            (e.g. "StopPoint", "StopArea", "EntryExit", "Bench"), distance in
            metres, and id when it is a stop ID usable with get_departures. Set
            false for every field, including coordinates and the raw TfNSW
            properties.
    """
    locations = await call(
        ctx,
        "find_nearby",
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        type_1=type_1,
        draw_class=draw_class,
    )
    return concise_capped(locations, max_results, "locations", concise, nearby_payload)
