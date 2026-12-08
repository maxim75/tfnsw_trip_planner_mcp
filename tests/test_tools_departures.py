"""Tests for get_departures."""

import json
from datetime import datetime

from builders import (
    at,
    make_stop_event,
)

from tfnsw_trip_planner_mcp import server
from tfnsw_trip_planner_mcp.serialization import to_jsonable


async def test_get_departures_forwards_arguments(ctx, client):
    client.get_departures.return_value = []

    await server.get_departures(
        stop_id="200020", when="2026-08-30T09:15", platform_id="1", realtime=False, ctx=ctx
    )

    client.get_departures.assert_called_once_with(
        stop_id="200020",
        when=datetime(2026, 8, 30, 9, 15),
        platform_id="1",
        realtime=False,
    )


async def test_get_departures_wraps_results(ctx, client):
    client.get_departures.return_value = ["d1", "d2"]

    assert await server.get_departures(stop_id="200020", ctx=ctx) == {
        "count": 2,
        "returned": 2,
        "concise": True,
        "departures": ["d1", "d2"],
    }


async def test_get_departures_is_concise_by_default(ctx, client):
    client.get_departures.return_value = [
        make_stop_event(dep=at(18, 36), dep_est=at(18, 41)),
        make_stop_event(dep=at(18, 50), number="T8"),
    ]

    result = await server.get_departures(stop_id="200060", ctx=ctx)

    assert result["concise"] is True
    assert result["departures"] == [
        {
            "departure_planned": "2026-09-08T18:36:00+10:00",
            "departure_estimated": "2026-09-08T18:41:00+10:00",
            "transportation": {"name": "Sydney Trains Network", "number": "T4"},
        },
        {
            # A null estimate is kept: it says "no live data", which is itself
            # an answer to "is it running late".
            "departure_planned": "2026-09-08T18:50:00+10:00",
            "departure_estimated": None,
            "transportation": {"name": "Sydney Trains Network", "number": "T8"},
        },
    ]


async def test_get_departures_concise_false_returns_every_field(ctx, client):
    event = make_stop_event(dep=at(18, 36), dep_est=at(18, 41))
    client.get_departures.return_value = [event]

    result = await server.get_departures(stop_id="200060", concise=False, ctx=ctx)

    assert result["concise"] is False
    assert result["departures"] == [to_jsonable(event)]
    assert result["departures"][0]["location"]["name"]
    assert result["departures"][0]["onwards_locations"]


async def test_get_departures_concise_is_far_smaller(ctx, client):
    client.get_departures.return_value = [
        make_stop_event(dep=at(18, 36), dep_est=at(18, 41)) for _ in range(40)
    ]

    concise = await server.get_departures(stop_id="200060", ctx=ctx)
    full = await server.get_departures(stop_id="200060", concise=False, ctx=ctx)

    assert len(json.dumps(concise)) < len(json.dumps(full)) / 4
