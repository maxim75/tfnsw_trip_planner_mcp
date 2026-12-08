"""One process-wide HTTP connection pool, shared by every per-call session.

Credentials never touch it: the pool holds sockets to the TfNSW host and nothing
about who is calling. See :func:`.auth.client_for` for why sessions stay per-call.
"""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter

__all__ = ["pooled_session"]


class _SharedPoolAdapter(HTTPAdapter):
    """An adapter whose connection pool outlives the sessions that mount it.

    ``Session.close()`` closes every adapter it holds. Each tool call gets its
    own short-lived session, so the default behaviour would discard the
    connection pool with it and every call would pay a fresh TCP and TLS
    handshake. Closing is therefore a no-op here: the pool is process-wide and
    is torn down only when the process exits.
    """

    def close(self) -> None:  # pragma: no cover - trivial override
        pass


# Shared across every caller. This is safe precisely because a connection pool
# is keyed by host, not by credential: it holds sockets to
# api.transport.nsw.gov.au and nothing about who is calling. urllib3's
# PoolManager is thread-safe, which matters because tool calls run on anyio
# worker threads. `pool_maxsize` is raised well above the default 10 so
# concurrent calls are not serialised on a starved pool.
_SHARED_POOL = _SharedPoolAdapter(pool_connections=4, pool_maxsize=32)


def pooled_session() -> requests.Session:
    """Return a fresh session that borrows the process-wide connection pool."""
    session = requests.Session()
    session.mount("https://", _SHARED_POOL)
    session.mount("http://", _SHARED_POOL)
    return session
