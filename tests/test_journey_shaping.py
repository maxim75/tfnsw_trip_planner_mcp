"""Journey shape: the allowlist, the totals, and the detail levels."""

import json

import pytest
from builders import (
    at,
    make_journey,
    make_leg,
    make_stop,
    realistic_journey,
)
from tfnsw_trip_planner.models import Journey
from tfnsw_trip_planner.models.enums import TransportMode
from tfnsw_trip_planner.models.service_alert import ServiceAlert

from tfnsw_trip_planner_mcp import server

JOURNEY_TOOLS = {
    "plan_trip": {"origin_id": "A", "destination_id": "B"},
    "plan_trip_from_coordinate": {"latitude": 1.0, "longitude": 2.0, "destination_id": "B"},
    "plan_cycling_trip": {"origin_id": "A", "destination_id": "B"},
}


# ---- journey-level totals ------------------------------------------------


@pytest.mark.parametrize("tool_name", sorted(JOURNEY_TOOLS))
async def test_journey_carries_the_answer_without_reading_any_leg(tool_name, ctx, client):
    # Journey.departure_time/.arrival_time/.total_duration are @property, and
    # to_jsonable only walks dataclasses.fields(), so they never reached the
    # model — it had to rebuild the answer by reading all 22 leg objects.
    getattr(client, tool_name).return_value = [realistic_journey()]

    result = await getattr(server, tool_name)(**JOURNEY_TOOLS[tool_name], ctx=ctx)

    journey = result["journeys"][0]
    assert journey["departure"] == "2026-09-08T18:08:00+10:00"
    assert journey["arrival"] == "2026-09-08T19:31:00+10:00"
    # Door to door, 18:08 -> 19:31. The legs sum to only 50 minutes: the other
    # 33 are spent waiting between them, which tfnsw-trip-planner <=1.4.0 left
    # out, so the duration contradicted the two times printed beside it.
    assert journey["duration_min"] == 83
    assert journey["via"] == "Walk Alt → Bus → Train → Walk Alt"


async def test_changes_counts_interchanges_not_walking_legs(ctx, client):
    # Walk -> Bus -> Train -> Walk is ONE change, not three.
    client.plan_trip.return_value = [realistic_journey()]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert result["journeys"][0]["changes"] == 1


async def test_a_metro_leg_is_named_as_metro_and_counts_as_a_change(ctx, client):
    # tfnsw-trip-planner <=1.4.0 had no product class 2, so every Sydney Metro
    # leg came back as mode "UNKNOWN" and `via` read "Train → Unknown".
    client.plan_trip.return_value = [
        Journey(
            legs=[
                make_leg(mode=TransportMode.from_class(1)),
                make_leg(mode=TransportMode.from_class(2)),
            ]
        )
    ]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    journey = result["journeys"][0]
    assert [leg["mode"] for leg in journey["legs"]] == ["TRAIN", "METRO"]
    assert journey["via"] == "Train → Metro"
    assert journey["changes"] == 1


async def test_a_walk_only_journey_reports_zero_changes(ctx, client):
    client.plan_trip.return_value = [Journey(legs=[make_leg(mode=TransportMode.WALK)])]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert result["journeys"][0]["changes"] == 0


# ---- detail levels -------------------------------------------------------


async def test_answer_detail_omits_legs_entirely(ctx, client):
    client.plan_trip.return_value = [realistic_journey()]

    result = await server.plan_trip(origin_id="A", destination_id="B", detail="answer", ctx=ctx)

    journey = result["journeys"][0]
    assert "legs" not in journey
    assert journey["arrival"] == "2026-09-08T19:31:00+10:00"
    assert result["detail"] == "answer"


async def test_summary_detail_keeps_legs_but_not_geometry_or_stops(ctx, client):
    client.plan_trip.return_value = [realistic_journey()]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    leg = result["journeys"][0]["legs"][2]
    assert leg["mode"] == "TRAIN"
    assert leg["route"] == "South Coast Line"
    assert leg["duration_min"] == 40
    assert "coords" not in leg
    assert "stops" not in leg


async def test_stops_detail_lists_intermediate_stops_by_name_only(ctx, client):
    # The old "stops" level embedded 30 full Stop objects per leg (163 KB on a
    # real trip). A model reading a stop list wants the names, not each stop's
    # coordinates, wheelchair flags and property bag.
    client.plan_trip.return_value = [make_journey(legs=1)]

    result = await server.plan_trip(origin_id="A", destination_id="B", detail="stops", ctx=ctx)

    stops = result["journeys"][0]["legs"][0]["stops"]
    assert len(stops) == 30
    assert stops[0] == "S0", "an intermediate stop should serialize to its name"


async def test_full_detail_adds_geometry_as_compact_pairs(ctx, client):
    client.plan_trip.return_value = [make_journey(legs=1)]

    result = await server.plan_trip(origin_id="A", destination_id="B", detail="full", ctx=ctx)

    coords = result["journeys"][0]["legs"][0]["coords"]
    assert len(coords) == 250
    # [lat, lon] pairs, not {"latitude": .., "longitude": ..} objects.
    assert coords[0] == [-33.7, 150.3]


async def test_the_result_says_which_detail_level_it_used(ctx, client):
    client.plan_trip.return_value = [realistic_journey()]

    assert (await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx))["detail"] == (
        "summary"
    )
    assert (await server.plan_trip(origin_id="A", destination_id="B", detail="full", ctx=ctx))[
        "detail"
    ] == "full"


# ---- the allowlist -------------------------------------------------------


@pytest.mark.parametrize("junk", ["accessArray", "AREA_NIVEAU_DIVA", "areaGid", "pbyb", "area"])
async def test_raw_upstream_property_bags_never_reach_the_model(junk, ctx, client):
    # These were passed straight through because trimming was a blocklist.
    client.plan_trip.return_value = [realistic_journey()]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert junk not in json.dumps(result)


async def test_the_platform_survives_the_property_purge(ctx, client):
    # Dropping the property bag must not lose the one field inside it a
    # passenger actually needs.
    client.plan_trip.return_value = [make_journey(legs=1)]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert "Platform 25" in result["journeys"][0]["legs"][0]["from"]["name"]


async def test_the_platform_is_not_repeated_three_times(ctx, client):
    # It arrives under three keys and inside two of the three name widths.
    # Once is enough.
    client.plan_trip.return_value = [make_journey(legs=1)]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert json.dumps(result).count("Platform 25") == 1


async def test_a_platform_the_name_does_not_mention_is_still_surfaced(ctx, client):
    # The flip side: dropping the bag whenever the name looks sufficient would
    # lose the platform for stops whose name stops at the station.
    client.plan_trip.return_value = [
        Journey(
            legs=[
                make_leg(
                    origin=make_stop(
                        "Sydney, Central Station",
                        "Central Station",
                        dep=at(18, 36),
                        platform="Platform 25",
                    )
                )
            ]
        )
    ]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert result["journeys"][0]["legs"][0]["from"]["platform"] == "Platform 25"


async def test_a_realtime_estimate_equal_to_the_schedule_is_not_duplicated(ctx, client):
    # 20 of 22 timed stops on a real trip had estimated == planned exactly.
    client.plan_trip.return_value = [
        Journey(legs=[make_leg(origin=make_stop(dep=at(18, 36), dep_est=at(18, 36)))])
    ]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    origin = result["journeys"][0]["legs"][0]["from"]
    assert origin["departure"] == "2026-09-08T18:36:00+10:00"
    assert "scheduled_departure" not in origin


async def test_a_real_delay_is_reported_against_the_schedule(ctx, client):
    client.plan_trip.return_value = [
        Journey(legs=[make_leg(origin=make_stop(dep=at(18, 36), dep_est=at(18, 41)))])
    ]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    origin = result["journeys"][0]["legs"][0]["from"]
    assert origin["departure"] == "2026-09-08T18:41:00+10:00", "the estimate is what you catch"
    assert origin["scheduled_departure"] == "2026-09-08T18:36:00+10:00"


async def test_null_times_are_omitted_rather_than_serialized(ctx, client):
    # Half of all stop time fields on a real trip were null.
    client.plan_trip.return_value = [
        Journey(legs=[make_leg(origin=make_stop(dep=at(18, 36), dep_est=at(18, 36)))])
    ]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert "null" not in json.dumps(result)


async def test_walking_legs_omit_the_empty_transport_fields(ctx, client):
    # A walking leg's Transport block is 209 bytes of empty strings and -1s.
    client.plan_trip.return_value = [Journey(legs=[make_leg(mode=TransportMode.WALK_ALT)])]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    leg = result["journeys"][0]["legs"][0]
    assert leg["mode"] == "WALK_ALT"
    assert "route" not in leg
    assert "towards" not in leg


async def test_alerts_are_reduced_to_their_subtitles(ctx, client):
    alert = ServiceAlert(
        subtitle="Bus stop closure, Ultimo",
        url="https://transportnsw.info/alerts/details#/ems-59309",
        last_modification=None,
        affected_stops=[{"id": "x"}] * 40,
        affected_lines=[{"id": "y"}] * 40,
    )
    client.plan_trip.return_value = [Journey(legs=[make_leg(infos=[alert])])]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    leg = result["journeys"][0]["legs"][0]
    assert leg["alerts"] == ["Bus stop closure, Ultimo"]
    assert "affected_stops" not in json.dumps(result)


async def test_the_new_summary_is_far_smaller_than_the_old_passthrough(ctx, client):
    client.plan_trip.return_value = [realistic_journey() for _ in range(4)]

    summary = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)
    full = await server.plan_trip(origin_id="A", destination_id="B", detail="full", ctx=ctx)
    answer = await server.plan_trip(origin_id="A", destination_id="B", detail="answer", ctx=ctx)

    assert len(json.dumps(answer)) < len(json.dumps(summary)) / 4
    assert len(json.dumps(summary)) < len(json.dumps(full)) / 10


async def test_journeys_are_capped(ctx, client):
    client.plan_trip.return_value = [make_journey() for _ in range(9)]

    result = await server.plan_trip(origin_id="A", destination_id="B", max_results=2, ctx=ctx)

    assert result["count"] == 9
    assert result["returned"] == 2


async def test_every_leg_is_trimmed_not_just_the_first(ctx, client):
    client.plan_trip.return_value = [make_journey(legs=3)]

    result = await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    legs = result["journeys"][0]["legs"]
    assert len(legs) == 3
    assert all("coords" not in leg for leg in legs)
