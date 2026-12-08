"""Tool argument types and validation shared by several tools."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

CyclingProfileName = Literal["EASIER", "MODERATE", "MORE_DIRECT"]


JourneyDetail = Literal["answer", "summary", "stops", "full"]


# Rejects a nonsensical limit at schema validation, before it can reach a slice.
# A model passing -1 to mean "unlimited" is the case that matters.
PositiveInt = Annotated[int, Field(ge=1)]


def parse_when(value: str | None) -> datetime | None:
    """Parse an optional ISO 8601 ``when`` argument.

    A value without an offset is left naive, which the library reads as
    Australia/Sydney local time. Anything unparseable raises rather than being
    dropped — silently planning a trip for the wrong time is worse than an error.
    """
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise ToolError(
            f"Could not read {value!r} as a date/time. Use ISO 8601, for example "
            "'2026-08-30T09:15' (Sydney local time) or '2026-08-30T09:15+10:00'."
        ) from None


def check_endpoint(name: str | None, ident: str | None, label: str) -> None:
    """Reject an under- or over-specified end of a trip."""
    if name and ident:
        raise ToolError(
            f"Pass either {label} (a place name) or {label}_id (a stop ID), not both. "
            f"Got {label}={name!r} and {label}_id={ident!r}."
        )
    if not name and not ident:
        raise ToolError(
            f"A trip needs {'an' if label == 'origin' else 'a'} {label}: pass "
            f'{label}="<place name>" or {label}_id="<stop ID>".'
        )
