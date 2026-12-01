"""avery_calendar (read-only calendar payloads) and avery_analytics (rule evaluation)."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from mcp_server.shared import (
    _check_action,
    _get_client,
    _omit_none,
    _require_bare_day,
    _require_month_key,
    _require_naive_local,
    mcp,
)

_CALENDAR_ACTIONS = ("week", "month")
_ANALYTICS_ACTIONS = ("evaluate",)


def _require(value, name: str, action: str):
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_calendar(
    action: Annotated[str, Field(description=f"One of: {', '.join(_CALENDAR_ACTIONS)}.")],
    any_day: Annotated[str | None, Field(description='action="week": any single day inside the week you want, "YYYY-MM-DD" -- not necessarily its Monday. Required for week.')] = None,
    month: Annotated[str | None, Field(description='action="month": the month key, "YYYY-MM". Required for month.')] = None,
) -> object:
    """Read-only calendar payloads. week takes ANY day inside the week you want,
    not necessarily its Monday. month takes "YYYY-MM".

    Reading a week materialises it from the active routine if it has not been
    materialised yet -- that is expected, not a side effect to avoid.

    Args:
        action: One of week, month.
        any_day: Any day inside the target week, "YYYY-MM-DD". Required for week.
        month: The target month, "YYYY-MM". Required for month.
    """
    _check_action(action, _CALENDAR_ACTIONS, "avery_calendar")
    client = _get_client()

    if action == "week":
        _require(any_day, "any_day", action)
        _require_bare_day(any_day, "any_day")
        return await client.get(f"/api/weeks/{any_day}")

    _require(month, "month", action)
    _require_month_key(month, "month")
    return await client.get(f"/api/months/{month}")


@mcp.tool()
async def avery_analytics(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ANALYTICS_ACTIONS)}.")],
    period_start: Annotated[str | None, Field(description='Naive local start of the period, "YYYY-MM-DDTHH:MM:SS". No "Z", no "+HH:MM". Required for evaluate.')] = None,
    period_end: Annotated[str | None, Field(description='Naive local end of the period, "YYYY-MM-DDTHH:MM:SS". Must be after period_start. Required for evaluate.')] = None,
    rule_id: Annotated[int | None, Field(description="Which rule to evaluate against. Omit to use the active rule.")] = None,
) -> object:
    """Evaluates logged time against a rule and returns a verdict per group --
    on target, over, or under. Omit rule_id to use the active rule.

    A reversed period is rejected rather than returning every group "under",
    which would be indistinguishable from a month with nothing logged.

    Hidden categories still count: hiding changes only what the UI draws.

    Args:
        action: The only action is evaluate.
        period_start: Naive local start of the period. Required.
        period_end: Naive local end of the period, must be after period_start.
            Required.
        rule_id: Which rule to evaluate against. Omit to use the active rule.
    """
    _check_action(action, _ANALYTICS_ACTIONS, "avery_analytics")
    client = _get_client()

    _require(period_start, "period_start", action)
    _require(period_end, "period_end", action)
    _require_naive_local(period_start, "period_start")
    _require_naive_local(period_end, "period_end")

    body = _omit_none({
        "period_start": period_start, "period_end": period_end, "rule_id": rule_id,
    })
    return await client.post("/api/analytics/evaluate", json=body)
