"""Tests for result capping and the shape every list-returning tool shares."""

import pytest

from tfnsw_trip_planner_mcp import server
from tfnsw_trip_planner_mcp.shaping.common import capped


@pytest.mark.parametrize("bad", [0, -1, -100])
def test_capped_never_returns_more_than_asked_for_odd_limits(bad):
    # `items[:-1]` would return all-but-one, silently un-capping the result and
    # reintroducing the oversized payload that breaks the SSE transport. A model
    # passing -1 to mean "no limit" is a realistic way to trigger that.
    result = capped(list(range(281)), bad, "alerts")

    assert result["count"] == 281
    assert result["returned"] == 1
    assert len(result["alerts"]) == 1


def test_capped_passes_through_when_under_the_limit():
    result = capped([1, 2], 50, "alerts")

    assert result == {"count": 2, "returned": 2, "alerts": [1, 2]}


def test_capped_without_a_limit_reports_everything():
    result = capped(list(range(7)), None, "journeys")

    assert result["count"] == 7
    assert result["returned"] == 7
    assert len(result["journeys"]) == 7


LIST_TOOL_KEYS = {
    "find_stop": "locations",
    "plan_trip": "journeys",
    "plan_trip_from_coordinate": "journeys",
    "plan_cycling_trip": "journeys",
    "get_departures": "departures",
    "get_alerts": "alerts",
    "find_nearby": "locations",
    "get_vehicle_positions": "vehicles",
}


LIST_TOOL_ARGS = {
    "find_stop": {"query": "x"},
    "plan_trip": {"origin_id": "A", "destination_id": "B"},
    "plan_trip_from_coordinate": {"latitude": 1.0, "longitude": 2.0, "destination_id": "B"},
    "plan_cycling_trip": {"origin_id": "A", "destination_id": "B"},
    "get_departures": {"stop_id": "A"},
    "get_alerts": {},
    "find_nearby": {"latitude": 1.0, "longitude": 2.0},
    "get_vehicle_positions": {"mode": "buses"},
}


LIBRARY_METHOD = {"get_vehicle_positions": "vehicle_positions"}


@pytest.mark.parametrize("tool_name", sorted(LIST_TOOL_KEYS))
async def test_every_list_tool_returns_the_same_shape(tool_name, ctx, client):
    # One shape for every list-returning tool, so a caller can always read
    # `returned` and always trust `count` to be the true total.
    getattr(client, LIBRARY_METHOD.get(tool_name, tool_name)).return_value = ["a", "b"]

    result = await getattr(server, tool_name)(**LIST_TOOL_ARGS[tool_name], ctx=ctx)

    # Journey tools additionally report the detail level they applied, and
    # get_departures whether it trimmed each departure.
    assert {"count", "returned", LIST_TOOL_KEYS[tool_name]} <= set(result)
    assert set(result) - {"detail", "concise"} == {"count", "returned", LIST_TOOL_KEYS[tool_name]}
    assert result["count"] == 2
    assert result["returned"] == 2
