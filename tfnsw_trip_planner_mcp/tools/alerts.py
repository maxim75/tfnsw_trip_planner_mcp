"""Service Alert API tool."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import Context

from ..args import PositiveInt, parse_when
from ..calls import call
from ..shaping.common import concise_capped
from ..shaping.concise import alert_payload


async def get_alerts(
    ctx: Context,
    when: str | None = None,
    stop_id: str | None = None,
    current_only: bool = True,
    max_results: PositiveInt = 20,
    concise: bool = True,
) -> dict[str, Any]:
    """Retrieve service alerts: disruptions, trackwork and planned changes.

    Pass a stop_id whenever you can. A network-wide fetch returns every alert in
    NSW — hundreds of them — so results are capped: `count` is the true total
    and `returned` is how many are included.

    Args:
        when: Optional ISO 8601 date/time to check alerts for; Sydney local time
            if no offset given. Defaults to now.
        stop_id: Restrict to alerts affecting one stop. Omit for network-wide.
        current_only: Only alerts in effect now. Set false to also include
            historic ones that are no longer in effect.
        max_results: Maximum alerts to return.
        concise: Return each alert's subtitle, url, last_modification, and the
            affected_lines and affected_stops as lists of line numbers and stop
            names. Set false for the full line and stop objects, including
            operators, stop IDs and affected trip timetables — which can run to
            tens of KB for a single alert.
    """
    alerts = await call(
        ctx, "get_alerts", when=parse_when(when), stop_id=stop_id, current_only=current_only
    )
    return concise_capped(alerts, max_results, "alerts", concise, alert_payload)
