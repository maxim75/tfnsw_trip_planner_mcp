"""Cross-cutting tests: auth and the mapping of library errors to tool errors."""

import pytest
from conftest import FakeContext
from mcp.server.mcpserver.exceptions import ToolError
from tfnsw_trip_planner import APIError, NetworkError, RateLimitError

from tfnsw_trip_planner_mcp import auth, server


async def test_a_missing_api_key_becomes_an_actionable_tool_error(client, ctx_without_key):
    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=ctx_without_key)

    assert "X-API-Key" in str(excinfo.value)
    client.find_stop.assert_not_called()


async def test_api_errors_are_reported_with_their_status_code(ctx, client):
    client.find_stop.side_effect = APIError("API error 403: forbidden", status_code=403)

    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=ctx)

    assert "403" in str(excinfo.value)


async def test_an_upstream_error_on_a_200_response_reaches_the_caller(ctx, client):
    # tfnsw-trip-planner 1.5.0 raises for errors TfNSW reports in the body of an
    # HTTP 200, where it used to return []. Verbatim from the live API for an
    # address ID planned as type "stop". The text is the only thing telling a
    # model its input was wrong rather than that no route exists.
    client.plan_trip.side_effect = APIError(
        "API error: origin: stop invalid; destination: stop invalid", status_code=200, code=-2000
    )

    with pytest.raises(ToolError) as excinfo:
        await server.plan_trip(origin_id="A", destination_id="B", ctx=ctx)

    assert "stop invalid" in str(excinfo.value)


async def test_a_rate_limit_tells_the_caller_to_back_off(ctx, client):
    client.find_stop.side_effect = RateLimitError("Rate limit or quota exceeded", retry_after=12.4)

    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=ctx)

    message = str(excinfo.value)
    assert "rate limit" in message.lower()
    assert "12s" in message
    assert "Do not retry immediately" in message


async def test_a_rate_limit_without_retry_after_still_reads_cleanly(ctx, client):
    client.find_stop.side_effect = RateLimitError("Rate limit or quota exceeded")

    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=ctx)

    assert "wait" not in str(excinfo.value)


async def test_the_api_key_never_appears_in_a_rate_limit_message(ctx, client):
    client.find_stop.side_effect = RateLimitError("Rate limit exceeded for test-key")

    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=ctx)

    assert "test-key" not in str(excinfo.value)


async def test_network_errors_are_reported_as_tool_errors(ctx, client):
    client.get_departures.side_effect = NetworkError("Connection error: refused")

    with pytest.raises(ToolError) as excinfo:
        await server.get_departures(stop_id="200020", ctx=ctx)

    assert "Connection error" in str(excinfo.value)


async def test_the_api_key_never_appears_in_an_error_message(ctx, client):
    client.find_stop.side_effect = APIError("API error 401: bad key test-key", status_code=401)

    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=ctx)

    assert "test-key" not in str(excinfo.value)


async def test_every_tool_call_closes_its_client(ctx, client):
    client.find_stop.return_value = []

    await server.find_stop(query="Circular Quay", ctx=ctx)

    client.close.assert_called_once()


@pytest.mark.parametrize("header", ["apikey test-key", "Bearer test-key", "  test-key  "])
async def test_a_prefixed_header_key_never_appears_in_an_error_message(header, client):
    # The key TfNSW receives is the normalised one, without the scheme or the
    # whitespace, so that is the string an upstream error could echo back.
    client.find_stop.side_effect = APIError("API error 401: bad key test-key", status_code=401)

    with pytest.raises(ToolError) as excinfo:
        await server.find_stop(query="Circular Quay", ctx=FakeContext({"X-API-Key": header}))

    assert "test-key" not in str(excinfo.value)
    assert "[redacted]" in str(excinfo.value)


async def test_the_stdio_key_never_appears_in_an_error_message(client):
    # Under stdio there are no headers: the key comes from TFNSW_API_KEY.
    auth.set_stdio_api_key("stdio-secret")
    try:
        client.find_stop.side_effect = NetworkError("refused for key stdio-secret")
        stdio_ctx = FakeContext()
        stdio_ctx.headers = None

        with pytest.raises(ToolError) as excinfo:
            await server.find_stop(query="Circular Quay", ctx=stdio_ctx)
    finally:
        auth.set_stdio_api_key(None)

    assert "stdio-secret" not in str(excinfo.value)
    assert "[redacted]" in str(excinfo.value)
