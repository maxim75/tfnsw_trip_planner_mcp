"""Tests for find_nearby."""

import json

from builders import (
    make_location,
    make_nearby,
)

from tfnsw_trip_planner_mcp import server
from tfnsw_trip_planner_mcp.serialization import to_jsonable


async def test_find_nearby_forwards_arguments(ctx, client):
    client.find_nearby.return_value = [make_location()]

    result = await server.find_nearby(
        latitude=-33.8613, longitude=151.2107, radius_m=1000, draw_class=2, ctx=ctx
    )

    client.find_nearby.assert_called_once_with(
        latitude=-33.8613,
        longitude=151.2107,
        radius_m=1000,
        type_1="GIS_POINT",
        draw_class=2,
    )
    assert result["count"] == 1
    assert result["returned"] == 1


async def test_find_nearby_caps_results_and_reports_the_real_total(ctx, client):
    # A 500m radius around Circular Quay really does return ~618 locations.
    client.find_nearby.return_value = [make_location() for _ in range(618)]

    result = await server.find_nearby(latitude=-33.8613, longitude=151.2107, max_results=3, ctx=ctx)

    assert result["count"] == 618
    assert result["returned"] == 3
    assert len(result["locations"]) == 3


async def test_find_nearby_is_capped_by_default(ctx, client):
    client.find_nearby.return_value = [make_location() for _ in range(618)]

    result = await server.find_nearby(latitude=-33.8613, longitude=151.2107, ctx=ctx)

    assert result["returned"] < 618, "a nearby search must be capped by default"


async def test_find_nearby_is_concise_by_default(ctx, client):
    client.find_nearby.return_value = [
        make_nearby(),
        make_nearby(name="Central, Platform 8", draw_class="StopPoint", description="2000328"),
        make_nearby(
            name="Central Station, Eddy Av, Stand B", draw_class="StopArea", description="200051"
        ),
        # 359 of 497 real results near Central had no name at all — mostly
        # benches. The kind is then the only thing that says what it is.
        make_nearby(name="", draw_class="Bench", description="", distance=22),
    ]

    result = await server.find_nearby(latitude=-33.8832, longitude=151.2069, ctx=ctx)

    assert result["concise"] is True
    assert result["locations"] == [
        # An exit's description is its exit number, not a stop ID.
        {"name": "Exit 2: Eddy Ave", "kind": "EntryExit", "distance": 19},
        # A stop's ID is kept so a model can chain into get_departures.
        {"name": "Central, Platform 8", "kind": "StopPoint", "distance": 19, "id": "2000328"},
        {
            "name": "Central Station, Eddy Av, Stand B",
            "kind": "StopArea",
            "distance": 19,
            "id": "200051",
        },
        {"kind": "Bench", "distance": 22},
    ]


async def test_find_nearby_concise_keeps_a_plain_stop_id_and_falls_back_to_type(ctx, client):
    # Not what GIS_POINT returns, but another type_1 may: a Location with a
    # real ID and no draw class.
    client.find_nearby.return_value = [make_location(name="Circular Quay", loc_id="200020")]

    result = await server.find_nearby(latitude=-33.8613, longitude=151.2107, ctx=ctx)

    assert result["locations"] == [
        {"name": "Circular Quay", "kind": "stop", "distance": None, "id": "200020"}
    ]


async def test_find_nearby_concise_false_returns_every_field(ctx, client):
    location = make_nearby()
    client.find_nearby.return_value = [location]

    result = await server.find_nearby(latitude=-33.8832, longitude=151.2069, concise=False, ctx=ctx)

    assert result["concise"] is False
    assert result["locations"] == [to_jsonable(location)]
    assert result["locations"][0]["coord"]


async def test_find_nearby_concise_is_far_smaller(ctx, client):
    client.find_nearby.return_value = [make_nearby() for _ in range(50)]

    concise = await server.find_nearby(latitude=-33.8832, longitude=151.2069, ctx=ctx)
    full = await server.find_nearby(latitude=-33.8832, longitude=151.2069, concise=False, ctx=ctx)

    assert len(json.dumps(concise)) < len(json.dumps(full)) / 4
