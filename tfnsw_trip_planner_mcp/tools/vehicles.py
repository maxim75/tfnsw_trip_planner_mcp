"""GTFS-Realtime Vehicle Positions API tool."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from tfnsw_trip_planner import TripPlannerClient

from ..args import PositiveInt
from ..calls import call
from ..shaping.common import capped

# Taken from the library rather than restated here, so the two cannot drift.
# That drift is exactly what broke this before: a hand-written list included
# "sydneytrains", which 404s on the v1 endpoint the library used to hardcode,
# so a feed that does exist was first advertised-but-broken and then removed
# outright. tfnsw-trip-planner 1.4.0 routes the superseded feeds (Sydney Trains
# and Inner West Light Rail) to the v2 endpoint that actually serves them.
VEHICLE_POSITION_MODES = TripPlannerClient.VEHICLE_POSITION_MODES


async def get_vehicle_positions(
    mode: str,
    ctx: Context,
    max_results: PositiveInt = 100,
) -> dict[str, Any]:
    """Fetch live GPS positions of vehicles currently running on a network.

    Unlike the other tools, which return timing estimates, this returns where
    each vehicle physically is. Note this feed is a separate product on the
    TfNSW Open Data portal — your API key must be subscribed to it as well.

    Feeds can carry thousands of vehicles, so results are capped: `count` is the
    true feed size and `returned` is how many are included.

    Args:
        mode: Which feed to read. One of "buses", "sydneytrains", "metro",
            "nswtrains", "ferries/sydneyferries", "lightrail/cbdandsoutheast",
            "lightrail/innerwest", "lightrail/newcastle",
            "lightrail/parramatta".
        max_results: Maximum vehicles to return.
    """
    if mode not in VEHICLE_POSITION_MODES:
        # An unknown feed otherwise reaches TfNSW and returns an opaque 404.
        # Naming the valid feeds lets the model correct itself in one step.
        raise ToolError(
            f"Unknown vehicle position feed {mode!r}. Valid feeds are: "
            + ", ".join(VEHICLE_POSITION_MODES)
        )
    vehicles = await call(ctx, "vehicle_positions", mode=mode)
    return capped(vehicles, max_results, "vehicles")
