"""Tests for parsing the `when` argument."""

from datetime import datetime

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from tfnsw_trip_planner_mcp.server import parse_when


def test_parse_when_returns_none_for_none():
    assert parse_when(None) is None


def test_parse_when_accepts_naive_iso_and_leaves_it_naive():
    # The library reads a naive datetime as Sydney local time, which is what a
    # caller asking for "09:15" almost certainly means.
    assert parse_when("2026-08-30T09:15") == datetime(2026, 8, 30, 9, 15)


def test_parse_when_preserves_an_explicit_offset():
    parsed = parse_when("2026-08-30T09:15:00+10:00")
    assert parsed.utcoffset().total_seconds() == 36000


def test_parse_when_accepts_a_bare_date():
    assert parse_when("2026-08-30") == datetime(2026, 8, 30, 0, 0)


@pytest.mark.parametrize("bad", ["tomorrow", "30/08/2026", "09:15", ""])
def test_parse_when_rejects_unparseable_values_loudly(bad):
    # Silently dropping a bad `when` would return departures for the wrong time,
    # which is worse than an error.
    with pytest.raises(ToolError) as excinfo:
        parse_when(bad)
    assert "ISO 8601" in str(excinfo.value)
