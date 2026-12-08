"""Tests for the trip planning tools: arguments and place-name resolution."""

from datetime import datetime

import pytest
from builders import at, make_journey, make_leg, make_location, make_stop
from mcp.server.mcpserver.exceptions import ToolError
from tfnsw_trip_planner.models import Journey
from tfnsw_trip_planner.models.enums import CyclingProfile

from tfnsw_trip_planner_mcp import server


async def test_plan_trip_uses_library_defaults(ctx, client):
    client.plan_trip.return_value = []

    await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    client.plan_trip.assert_called_once_with(
        origin_id="A",
        destination_id="B",
        when=None,
        arrive_by=False,
        origin_type="any",
        destination_type="any",
        realtime=True,
        wheelchair=False,
    )


async def test_plan_trip_defaults_to_any_so_address_ids_resolve(ctx, client):
    # Regression, verified against the live API: find_stop resolves an address to
    # a `streetID:...` ID of type "singlehouse". Planning with type_origin="stop"
    # — the old default — returns ZERO journeys for it, while "any" returns four.
    # The old default therefore silently failed the commonest question there is
    # ("how do I get from my place to theirs") and cost a wasted retry.
    client.plan_trip.return_value = []

    await server.plan_trip(
        origin_id="streetID:1500000010:100:95301023:-1:Harris St:Pyrmont",
        ctx=ctx,
        destination_id="streetID:1500000096:32:95357012:-1:Geelong Rd:Engadine",
    )

    kwargs = client.plan_trip.call_args.kwargs
    assert kwargs["origin_type"] == "any"
    assert kwargs["destination_type"] == "any"


async def test_plan_trip_parses_when_and_forwards_flags(ctx, client):
    client.plan_trip.return_value = []

    await server.plan_trip(
        origin_id="A",
        destination_id="B",
        when="2026-08-30T09:15",
        arrive_by=True,
        origin_type="coord",
        destination_type="poi",
        realtime=False,
        wheelchair=True,
        ctx=ctx,
    )

    kwargs = client.plan_trip.call_args.kwargs
    assert kwargs["when"] == datetime(2026, 8, 30, 9, 15)
    assert kwargs["arrive_by"] is True
    assert kwargs["origin_type"] == "coord"
    assert kwargs["destination_type"] == "poi"
    assert kwargs["realtime"] is False
    assert kwargs["wheelchair"] is True


async def test_plan_trip_wraps_journeys(ctx, client):
    client.plan_trip.return_value = ["j1", "j2", "j3"]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert result["count"] == 3
    assert result["returned"] == 3
    assert result["journeys"] == ["j1", "j2", "j3"]


async def test_plan_trip_from_coordinate_forwards_the_coordinate(ctx, client):
    client.plan_trip_from_coordinate.return_value = []

    await server.plan_trip_from_coordinate(
        latitude=-33.8613, longitude=151.2107, destination_id="B", ctx=ctx
    )

    client.plan_trip_from_coordinate.assert_called_once_with(
        latitude=-33.8613,
        longitude=151.2107,
        destination_id="B",
        when=None,
        arrive_by=False,
        realtime=True,
        wheelchair=False,
    )


async def test_plan_cycling_trip_coerces_the_profile_to_the_library_enum(ctx, client):
    client.plan_cycling_trip.return_value = []

    await server.plan_cycling_trip(origin_id="A", destination_id="B", profile="EASIER", ctx=ctx)

    kwargs = client.plan_cycling_trip.call_args.kwargs
    assert kwargs["profile"] is CyclingProfile.EASIER


async def test_plan_cycling_trip_defaults_match_the_library(ctx, client):
    client.plan_cycling_trip.return_value = []

    await server.plan_cycling_trip(origin_id="A", destination_id="B", ctx=ctx)

    client.plan_cycling_trip.assert_called_once_with(
        origin_id="A",
        destination_id="B",
        profile=CyclingProfile.MODERATE,
        when=None,
        bike_only=True,
        max_time_minutes=240,
        cycle_speed=16,
    )


# ---- resolving place names inside plan_trip (three tool calls -> one) ----


async def test_plan_trip_accepts_place_names_and_resolves_them(ctx, client):
    # The whole point: "from 100 Harris Street to 32 Geelong Rd" used to cost
    # two best_stop round trips through the model before planning could start.
    client.best_stop.side_effect = [
        make_location("100 Harris St, Pyrmont", "streetID:100"),
        make_location("32 Geelong Rd, Engadine", "streetID:32"),
    ]
    client.plan_trip.return_value = []

    await server.plan_trip(origin="100 Harris Street Pyrmont", destination="32 Geelong Rd", ctx=ctx)

    assert [c.kwargs["query"] for c in client.best_stop.call_args_list] == [
        "100 Harris Street Pyrmont",
        "32 Geelong Rd",
    ]
    kwargs = client.plan_trip.call_args.kwargs
    assert kwargs["origin_id"] == "streetID:100"
    assert kwargs["destination_id"] == "streetID:32"


async def test_resolution_reuses_one_client_for_all_three_upstream_calls(ctx, client):
    # Resolving inside the tool is only a win if it does not pay the client
    # setup cost three times over.
    client.best_stop.side_effect = [make_location(), make_location()]
    client.plan_trip.return_value = []

    await server.plan_trip(origin="Circular Quay", destination="Bondi Junction", ctx=ctx)

    client.close.assert_called_once()


async def test_resolved_names_report_what_they_matched(ctx, client):
    # A model must be able to see that "Harris St" became "100 Harris St,
    # Pyrmont" — silently planning from the wrong place is the failure mode.
    client.best_stop.side_effect = [
        make_location("100 Harris St, Pyrmont", "streetID:100"),
        make_location("32 Geelong Rd, Engadine", "streetID:32"),
    ]
    client.plan_trip.return_value = []

    result = await server.plan_trip(
        origin="100 Harris Street", destination="32 Geelong Rd", ctx=ctx
    )

    assert result["origin"]["name"] == "100 Harris St, Pyrmont"
    assert result["destination"]["name"] == "32 Geelong Rd, Engadine"


async def test_an_unresolvable_name_is_an_actionable_error(ctx, client):
    client.best_stop.side_effect = [None]

    with pytest.raises(ToolError) as excinfo:
        await server.plan_trip(origin="Nowhere At All", destination="Bondi Junction", ctx=ctx)

    assert "Nowhere At All" in str(excinfo.value)
    client.plan_trip.assert_not_called()


async def test_plan_trip_requires_an_origin_of_some_kind(ctx, client):
    with pytest.raises(ToolError) as excinfo:
        await server.plan_trip(destination_id="B", ctx=ctx)

    assert "origin" in str(excinfo.value).lower()
    client.plan_trip.assert_not_called()


async def test_plan_trip_rejects_a_name_and_an_id_for_the_same_end(ctx, client):
    # Ambiguous: silently preferring one would plan a trip the caller did not ask
    # for, which is the exact class of error that is hardest to notice.
    with pytest.raises(ToolError):
        await server.plan_trip(
            origin="Circular Quay", origin_id="200020", destination_id="B", ctx=ctx
        )

    client.plan_trip.assert_not_called()


async def test_an_id_still_works_without_any_resolution(ctx, client):
    client.plan_trip.return_value = []

    await server.plan_trip(origin_id="200020", destination_id="200070", ctx=ctx)

    client.best_stop.assert_not_called()


async def test_opaque_composite_ids_are_not_echoed_into_legs(ctx, client):
    # An address resolves to a 129-byte `streetID:...` blob. It is kept in the
    # top-level origin/destination echo (where it identifies what was matched),
    # but inside a leg it is pure weight: get_departures and get_alerts take
    # numeric stop IDs, so a composite ID cannot be chained anywhere.
    address = "streetID:1500000010:100:95301023:-1:Harris St:Pyrmont:Harris St"
    client.plan_trip.return_value = [
        Journey(
            legs=[
                make_leg(
                    origin=make_stop(
                        "Pyrmont, 100 Harris St",
                        "100 Harris St",
                        address,
                        dep=at(18, 8),
                        platform=None,
                    )
                )
            ]
        )
    ]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    origin = result["journeys"][0]["legs"][0]["from"]
    assert origin["name"] == "100 Harris St", "the name still identifies the place"
    assert "id" not in origin


async def test_numeric_stop_ids_are_still_echoed_for_chaining(ctx, client):
    client.plan_trip.return_value = [make_journey(legs=1)]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert result["journeys"][0]["legs"][0]["from"]["id"] == "200060"


async def test_a_poor_fuzzy_match_is_refused_and_names_what_it_found(ctx, client):
    # TfNSW's stop finder almost never returns nothing — it returns its best
    # guess with a score. Measured against the live API: real places score 250
    # (addresses) to 996 (stations), while nonsense scores 47-154.
    # "Zzzqqxnowhere Placeton" really does resolve to "Iceton Pl, Yass" at 108.
    # Planning that trip silently is the worst possible outcome, so refuse it and
    # name the candidate, which lets a model confirm or correct in one step.
    client.best_stop.side_effect = [make_location("Iceton Pl, Yass", "s1", match_quality=108)]

    with pytest.raises(ToolError) as excinfo:
        await server.plan_trip(origin="Zzzqqxnowhere Placeton", destination_id="B", ctx=ctx)

    message = str(excinfo.value)
    assert "Zzzqqxnowhere Placeton" in message, "the error must quote what was asked for"
    assert "Iceton Pl, Yass" in message, "and name the weak candidate it declined to use"
    client.plan_trip.assert_not_called()


async def test_an_address_grade_match_is_good_enough_to_plan(ctx, client):
    # Addresses score exactly 250 — far below a station's ~987, but a real match.
    # A threshold that rejected these would break the commonest question there is.
    client.best_stop.side_effect = [make_location("100 Harris St, Pyrmont", "s1", 250)]
    client.plan_trip.return_value = []

    result = await server.plan_trip(origin="100 Harris Street Pyrmont", destination_id="B", ctx=ctx)

    assert result["origin"]["name"] == "100 Harris St, Pyrmont"
