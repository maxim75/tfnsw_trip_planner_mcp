"""Running a library call for the caller, and mapping its errors to tool errors.

Every tool follows the same shape — resolve the caller's API key into a
short-lived client, run the (synchronous) library call on a worker thread, and
return JSON-safe data wrapped in an object. This module is the middle step.
"""

from __future__ import annotations

import functools
from typing import Any

import anyio.to_thread
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from tfnsw_trip_planner import APIError, NetworkError, RateLimitError

from .auth import MissingAPIKeyError, client_for, resolve_api_key


async def run(ctx: Context, work: Any) -> Any:
    """Run ``work(client)`` for the caller, off the event loop.

    Takes a callable rather than a method name so one tool can make several
    library calls against a *single* client — `plan_trip` resolving two place
    names before planning is the case that matters. Doing that here rather than
    making the model call `best_stop` twice turns three round trips into one,
    and pays the client-construction cost once instead of three times.
    """
    try:
        # Resolved up front so an error message can be scrubbed of the exact key
        # TfNSW received: the normalised one, whether it came from a header with
        # an `apikey`/`Bearer` prefix or from TFNSW_API_KEY under stdio.
        api_key = resolve_api_key(ctx)
    except MissingAPIKeyError as exc:
        raise ToolError(str(exc)) from None
    try:
        with client_for(ctx) as client:
            # The library is synchronous `requests`; a slow TfNSW response must
            # not block the event loop and stall every other in-flight call.
            return await anyio.to_thread.run_sync(functools.partial(work, client))
    except RateLimitError as exc:
        # Before APIError, which it subclasses. The library has already retried
        # with backoff by the time this is raised, so the one thing a model can
        # usefully do is stop: an immediate retry spends more of the same quota.
        wait = (
            f" TfNSW asked for a {round(exc.retry_after)}s wait."
            if exc.retry_after is not None
            else ""
        )
        raise ToolError(
            "TfNSW rate limit or quota exceeded for this API key, after automatic "
            f"retries.{wait} Do not retry immediately. ({_redact(api_key, str(exc))})"
        ) from None
    except APIError as exc:
        raise ToolError(f"TfNSW API request failed: {_redact(api_key, str(exc))}") from None
    except NetworkError as exc:
        raise ToolError(f"Could not reach the TfNSW API: {_redact(api_key, str(exc))}") from None
    except ImportError as exc:
        raise ToolError(str(exc)) from None


async def call(ctx: Context, method: str, **kwargs: Any) -> Any:
    """Run ``client.<method>(**kwargs)`` for the caller, off the event loop."""
    return await run(ctx, lambda client: getattr(client, method)(**kwargs))


def _redact(api_key: str, message: str) -> str:
    """Strip the caller's API key out of *message*, defensively.

    Upstream is not expected to echo the key back, but an error string reaches
    the model and the client's logs, so it is not the place to find out.
    """
    return message.replace(api_key, "[redacted]")
