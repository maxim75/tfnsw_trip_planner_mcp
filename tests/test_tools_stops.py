"""Tests for the stop finder tools: find_stop, find_stop_by_id, best_stop."""

from builders import make_location

from tfnsw_trip_planner_mcp import server


async def test_find_stop_forwards_arguments_and_wraps_results(ctx, client):
    client.find_stop.return_value = [make_location(), make_location("Wynyard", "10101100")]

    result = await server.find_stop(query="Circular Quay", ctx=ctx)

    client.find_stop.assert_called_once_with(
        query="Circular Quay", location_type="any", max_results=10
    )
    assert result["count"] == 2
    assert [loc["name"] for loc in result["locations"]] == ["Circular Quay", "Wynyard"]
    assert result["locations"][0]["type"] == "stop"


async def test_find_stop_passes_through_overrides(ctx, client):
    client.find_stop.return_value = []

    result = await server.find_stop(query="Town Hall", location_type="platform", limit=3, ctx=ctx)

    # `limit` is an upstream query limit, so it reaches the library as
    # max_results rather than truncating a fetched list locally.
    client.find_stop.assert_called_once_with(
        query="Town Hall", location_type="platform", max_results=3
    )
    assert result == {"count": 0, "returned": 0, "locations": []}


async def test_find_stop_by_id_returns_a_single_location(ctx, client):
    client.find_stop_by_id.return_value = make_location()

    result = await server.find_stop_by_id(stop_id="10101331", ctx=ctx)

    client.find_stop_by_id.assert_called_once_with(stop_id="10101331")
    assert result["location"]["id"] == "10101331"


async def test_find_stop_by_id_returns_null_when_not_found(ctx, client):
    client.find_stop_by_id.return_value = None

    assert await server.find_stop_by_id(stop_id="nope", ctx=ctx) == {"location": None}


async def test_best_stop_returns_a_single_location(ctx, client):
    client.best_stop.return_value = make_location()

    result = await server.best_stop(query="Circular Quay", ctx=ctx)

    client.best_stop.assert_called_once_with(query="Circular Quay")
    assert result["location"]["name"] == "Circular Quay"
