"""The MCP tools, one module per TfNSW API.

The functions here are plain coroutines; :mod:`..server` registers them. TOOLS is
the registration order, which is the order clients see in ``tools/list``.
"""

from .alerts import get_alerts
from .departures import get_departures
from .nearby import find_nearby
from .stops import best_stop, find_stop, find_stop_by_id
from .trips import plan_cycling_trip, plan_trip, plan_trip_from_coordinate
from .vehicles import get_vehicle_positions

TOOLS = (
    find_stop,
    find_stop_by_id,
    best_stop,
    plan_trip,
    plan_trip_from_coordinate,
    plan_cycling_trip,
    get_departures,
    get_alerts,
    find_nearby,
    get_vehicle_positions,
)

__all__ = ["TOOLS"]
