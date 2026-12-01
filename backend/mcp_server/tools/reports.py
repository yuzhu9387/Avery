"""avery_reports: monthly evaluations run against the active rule."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import _check_action, _get_client, _omit_none, mcp

_ACTIONS = ("list", "get", "run", "delete")


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_reports(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ACTIONS)}.")],
    report_id: Annotated[int | None, Field(description="Which report. Required for get, delete.")] = None,
    month: Annotated[str | None, Field(description='"YYYY-MM". Required for run; optional filter for list.')] = None,
) -> object:
    """Run, read, list and delete monthly evaluations.

    A report is a monthly evaluation: action="run" freezes the rule version
    that is active at that moment onto the new report (report.rule_id points
    at it) and computes real metrics against it. This is why avery_rules
    action="create" opens a fresh rule version instead of editing the current
    one in place -- so a report already run keeps pointing at the version
    that produced it and its numbers never change retroactively. (avery_rules
    action="update" edits the active version's fields in place instead; a
    report's rule_id then points at a definition that has since moved, but
    the metrics already frozen on the report do not change either way.)

    The report's narrative field is a HARDCODED PLACEHOLDER today -- the LLM
    writer that would generate real prose was never built. The metrics dict
    is real, computed data; the narrative string is not analysis at all. Do
    not read the narrative back to the user as if it were a generated
    summary -- summarize the metrics yourself instead.

    action="run" always inserts a new report for the given month, even if one
    already exists for it -- reports are append-only and there is no update
    action. It requires an active rule (see avery_rules action="active") and
    fails if there isn't one.

    action="delete" removes a report permanently; there is no undo, and any
    rule version it referenced remains free to be deleted afterward if
    nothing else still points at it.

    Args:
        action: One of list, get, run, delete.
        report_id: Which report, for the single-report actions.
        month: "YYYY-MM". Required for run; optional filter for list.
    """
    _check_action(action, _ACTIONS, "avery_reports")
    client = _get_client()

    if action == "list":
        params = _omit_none({"month": month})
        return await client.get("/api/reports", params=params or None)

    if action == "get":
        _require(report_id, "report_id", action)
        return await client.get(f"/api/reports/{report_id}")

    if action == "run":
        _require(month, "month", action)
        body = _omit_none({"month": month})
        return await client.post("/api/reports/run", json=body)

    _require(report_id, "report_id", action)
    await client.delete(f"/api/reports/{report_id}")
    return {"deleted": report_id}
