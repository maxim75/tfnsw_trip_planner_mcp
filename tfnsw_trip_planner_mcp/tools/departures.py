"""Departure API tool."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context

from ..args import parse_when
from ..calls import call
from ..shaping.common import concise_capped
from ..shaping.concise import departure_payload


async def get_departures(
    stop_id: str,
    ctx: Context,
    when: str | None = None,
    platform_id: str | None = None,
    realtime: bool = True,
    concise: bool = True,
) -> dict[str, Any]:
    """List upcoming departures from a stop — the live departure board.

    Args:
        stop_id: Stop ID to read departures for. Resolve names with find_stop.
        when: Optional ISO 8601 date/time to board from; Sydney local time if no
            offset given. Defaults to now.
        platform_id: Restrict to a single platform or stand.
        realtime: Include live delay information alongside scheduled times.
        concise: Return only departure_planned, departure_estimated (null when
            there is no live data) and transportation name and number per
            departure — enough for "when is the next train". Set false for every
            field, including the stop, platform, route and onward locations.
    """
    departures = await call(
        ctx,
        "get_departures",
        stop_id=stop_id,
        when=parse_when(when),
        platform_id=platform_id,
        realtime=realtime,
    )
    return concise_capped(departures, None, "departures", concise, departure_payload)
