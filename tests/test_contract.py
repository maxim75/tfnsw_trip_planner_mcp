"""The public MCP contract: tool names, order, descriptions and input schemas.

MCP clients and the models behind them read exactly what ``tools/list`` returns,
so a refactor must never change it by accident. The snapshot lives in
``tests/snapshots/contract.json``; regenerate it deliberately with
``UPDATE_SNAPSHOTS=1 uv run pytest tests/test_contract.py`` and review the diff.
"""

import json
import os
from pathlib import Path

from tfnsw_trip_planner_mcp.server import mcp

SNAPSHOT = Path(__file__).parent / "snapshots" / "contract.json"

EXPECTED_TOOLS = {
    "find_stop",
    "find_stop_by_id",
    "best_stop",
    "plan_trip",
    "plan_trip_from_coordinate",
    "plan_cycling_trip",
    "get_departures",
    "get_alerts",
    "find_nearby",
    "get_vehicle_positions",
}


async def _contract() -> dict:
    tools = await mcp.list_tools()
    return {
        "name": mcp.name,
        "title": mcp.title,
        "instructions": mcp.instructions,
        "tools": [tool.model_dump(mode="json", exclude_none=True, by_alias=True) for tool in tools],
    }


async def test_every_expected_tool_is_registered():
    assert {tool.name for tool in await mcp.list_tools()} == EXPECTED_TOOLS


async def test_the_public_contract_matches_the_snapshot():
    current = await _contract()
    if os.environ.get("UPDATE_SNAPSHOTS"):
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n")
    assert current == json.loads(SNAPSHOT.read_text())
