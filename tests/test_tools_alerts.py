"""Tests for get_alerts."""

import json

from builders import (
    make_alert,
    make_alert_line,
    make_alert_stop,
)

from tfnsw_trip_planner_mcp import server
from tfnsw_trip_planner_mcp.serialization import to_jsonable


async def test_get_alerts_forwards_arguments(ctx, client):
    client.get_alerts.return_value = []

    await server.get_alerts(stop_id="200020", current_only=False, ctx=ctx)

    client.get_alerts.assert_called_once_with(when=None, stop_id="200020", current_only=False)


async def test_get_alerts_wraps_results(ctx, client):
    client.get_alerts.return_value = ["a1"]

    assert await server.get_alerts(ctx=ctx) == {
        "count": 1,
        "returned": 1,
        "concise": True,
        "alerts": ["a1"],
    }


async def test_get_alerts_is_concise_by_default(ctx, client):
    client.get_alerts.return_value = [
        make_alert(
            # One Central alert really does list the same line many times over
            # (163 line objects for 112 distinct lines), so dedupe by number.
            lines=[make_alert_line("T2"), make_alert_line("T8"), make_alert_line("T2")],
            stops=[make_alert_stop("Strathfield Station"), make_alert_stop("Strathfield Station")],
        )
    ]

    result = await server.get_alerts(stop_id="200060", ctx=ctx)

    assert result["concise"] is True
    assert result["alerts"] == [
        {
            "subtitle": "Station Update - Central",
            "url": "https://transportnsw.info/alerts/details#/ems-59309",
            "last_modification": "2026-09-08T09:30:00+10:00",
            "affected_lines": ["T2", "T8"],
            "affected_stops": ["Strathfield Station"],
        }
    ]


async def test_get_alerts_concise_falls_back_to_the_line_name(ctx, client):
    line = make_alert_line("", name="Blue Mountains Line")
    client.get_alerts.return_value = [make_alert(lines=[line, {"id": "nameless"}])]

    result = await server.get_alerts(ctx=ctx)

    assert result["alerts"][0]["affected_lines"] == ["Blue Mountains Line"]


async def test_get_alerts_concise_false_returns_every_field(ctx, client):
    alert = make_alert(lines=[make_alert_line("T2")], stops=[make_alert_stop("Strathfield")])
    client.get_alerts.return_value = [alert]

    result = await server.get_alerts(concise=False, ctx=ctx)

    assert result["concise"] is False
    assert result["alerts"] == [to_jsonable(alert)]
    assert result["alerts"][0]["affected_lines"][0]["trips"]


async def test_get_alerts_concise_is_far_smaller(ctx, client):
    client.get_alerts.return_value = [
        make_alert(lines=[make_alert_line(f"T{i}") for i in range(10)]) for _ in range(20)
    ]

    concise = await server.get_alerts(ctx=ctx)
    full = await server.get_alerts(concise=False, ctx=ctx)

    assert len(json.dumps(concise)) < len(json.dumps(full)) / 10


async def test_get_alerts_caps_results_and_reports_the_real_total(ctx, client):
    # A network-wide alert fetch returns ~283 alerts / 1.3MB of JSON, which is
    # more than a single SSE event may carry (1MiB) and far more than a model
    # can read. Cap it, but keep the true total visible.
    client.get_alerts.return_value = list(range(283))

    result = await server.get_alerts(max_results=5, ctx=ctx)

    assert result["count"] == 283
    assert result["returned"] == 5
    assert result["alerts"] == [0, 1, 2, 3, 4]


async def test_get_alerts_default_cap_keeps_the_payload_transportable(ctx, client):
    client.get_alerts.return_value = list(range(283))

    result = await server.get_alerts(ctx=ctx)

    assert result["returned"] < 283, "an unfiltered alert fetch must be capped by default"
