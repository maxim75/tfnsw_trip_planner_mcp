"""Tests for get_vehicle_positions."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from tfnsw_trip_planner_mcp import server


async def test_get_vehicle_positions_caps_results_and_reports_the_real_total(ctx, client):
    client.vehicle_positions.return_value = list(range(250))

    result = await server.get_vehicle_positions(mode="buses", max_results=10, ctx=ctx)

    client.vehicle_positions.assert_called_once_with(mode="buses")
    # `count` must stay the true feed size so truncation is visible, not silent.
    assert result["count"] == 250
    assert result["returned"] == 10
    assert len(result["vehicles"]) == 10


async def test_get_vehicle_positions_returns_everything_when_under_the_cap(ctx, client):
    client.vehicle_positions.return_value = [1, 2, 3]

    result = await server.get_vehicle_positions(mode="metro", ctx=ctx)

    assert result == {"count": 3, "returned": 3, "vehicles": [1, 2, 3]}


@pytest.mark.parametrize("bad_mode", ["trains", "ferries", "lightrail", "regionbuses"])
async def test_get_vehicle_positions_rejects_an_unknown_feed(bad_mode, ctx, client):
    # An unknown mode otherwise reaches TfNSW and comes back as an opaque 404;
    # naming the valid feeds lets the model correct itself. These are the
    # plausible-but-wrong guesses: bare "ferries" and "lightrail" need a
    # sub-feed, and "trains" is neither sydneytrains nor nswtrains.
    with pytest.raises(ToolError) as excinfo:
        await server.get_vehicle_positions(mode=bad_mode, ctx=ctx)

    assert "buses" in str(excinfo.value), "the error should list the valid feeds"
    client.vehicle_positions.assert_not_called()


async def test_sydneytrains_is_accepted(ctx, client):
    # Regression: this was advertised, then wrongly removed as non-existent.
    # It is real, on the v2 endpoint that tfnsw-trip-planner 1.4.0 routes to.
    client.vehicle_positions.return_value = []

    await server.get_vehicle_positions(mode="sydneytrains", ctx=ctx)

    client.vehicle_positions.assert_called_once_with(mode="sydneytrains")


@pytest.mark.parametrize("mode", server.VEHICLE_POSITION_MODES)
async def test_every_documented_feed_is_accepted(mode, ctx, client):
    client.vehicle_positions.return_value = []

    await server.get_vehicle_positions(mode=mode, ctx=ctx)

    client.vehicle_positions.assert_called_once_with(mode=mode)


def test_the_documented_feeds_match_the_validated_ones():
    # Keeps the docstring the model reads in step with the tuple that is
    # actually enforced, so neither can drift from the other unnoticed.
    doc = server.get_vehicle_positions.__doc__
    for mode in server.VEHICLE_POSITION_MODES:
        assert mode in doc, f"{mode} is accepted but not documented"


async def test_get_vehicle_positions_explains_the_missing_realtime_extra(ctx, client):
    client.vehicle_positions.side_effect = ImportError("needs gtfs-realtime-bindings")

    with pytest.raises(ToolError) as excinfo:
        await server.get_vehicle_positions(mode="buses", ctx=ctx)
    assert "gtfs-realtime-bindings" in str(excinfo.value)
