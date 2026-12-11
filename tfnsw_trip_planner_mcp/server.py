"""The MCP server: one tool per public method of ``TripPlannerClient``.

The tools themselves live in :mod:`.tools`, one module per TfNSW API. This
module builds the server and registers them, in the order ``tools/list`` shows.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__
from .args import parse_when
from .auth import API_KEY_ENV, API_KEY_HEADER
from .tools import TOOLS
from .tools.alerts import get_alerts
from .tools.departures import get_departures
from .tools.nearby import find_nearby
from .tools.stops import best_stop, find_stop, find_stop_by_id
from .tools.trips import plan_cycling_trip, plan_trip, plan_trip_from_coordinate
from .tools.vehicles import VEHICLE_POSITION_MODES, get_vehicle_positions

__all__ = [
    "INSTRUCTIONS",
    "VEHICLE_POSITION_MODES",
    "best_stop",
    "find_nearby",
    "find_stop",
    "find_stop_by_id",
    "get_alerts",
    "get_departures",
    "get_vehicle_positions",
    "mcp",
    "parse_when",
    "plan_cycling_trip",
    "plan_trip",
    "plan_trip_from_coordinate",
]

INSTRUCTIONS = f"""\
Live public transport data for Sydney and New South Wales, Australia, from the
Transport for NSW Open Data APIs.

Over HTTP, every request must carry a TfNSW API key in the {API_KEY_HEADER}
header. Over stdio, the key comes from the {API_KEY_ENV} environment variable
of the server process.

To plan a journey, call plan_trip with plain place names — origin="100 Harris
Street Pyrmont", destination="Bondi Junction". It resolves them itself, so do
NOT call find_stop or best_stop first; that costs two extra round trips and
answers nothing plan_trip cannot.

Use find_stop or best_stop only when the caller wants to see the candidate
matches for an ambiguous name, or when you need a stop ID for get_departures,
which does still take an ID.

plan_trip defaults to detail="summary". For "when do I arrive" or "how long does
it take", pass detail="answer" instead — it returns the times, duration and
number of changes without any of the per-leg data.

All times are Australia/Sydney local time.
"""


mcp = MCPServer(
    "tfnsw-trip-planner",
    title="Transport for NSW Trip Planner",
    version=__version__,
    instructions=INSTRUCTIONS,
    website_url="https://opendata.transport.nsw.gov.au",
)


for _tool in TOOLS:
    mcp.tool()(_tool)
