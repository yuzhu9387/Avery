from __future__ import annotations

from datetime import datetime, timedelta
from datetime import date as _date
from typing import Annotated

from pydantic import Field

from mcp_server.shared import _get_client, _OPEN_TASK_STATUSES, mcp


@mcp.tool()
async def avery_today(
    date: Annotated[
        str | None,
        Field(
            description=(
                "The day to look at, as \"YYYY-MM-DD\". Omit to use today."
            ),
        ),
    ] = None,
) -> dict:
    """One call to answer "what does my day look like".

    Returns separate lists -- do not merge them or treat one as a summary of
    another:

    - "schedule": calendar events for the day (meetings, appointments, work
      sessions), each with its time range and whether it's marked done.
    - "tasks_today": to-dos planned for this day (with planned_time when they
      have a slot).
    - "overdue": unfinished to-dos planned for an earlier day. This is the one
      meaning of overdue; a past due_date is reported per task as past_due.
    - "open_tasks": every to-do with status todo or doing, scheduled or not.
      Most have no planned day -- that is normal, not something to fix.

    Args:
        date: The day to look at, as "YYYY-MM-DD". Defaults to today.
    """
    client = _get_client()
    day = _date.fromisoformat(date) if date else _date.today()
    day_start = datetime.combine(day, datetime.min.time())
    day_end = day_start + timedelta(days=1)
    next_day = (day + timedelta(days=1)).isoformat()

    events = await client.get(
        "/api/events",
        params={"start": day_start.isoformat(), "end": day_end.isoformat()},
    )
    planned_today = await client.get(
        "/api/tasks", params={"planned_from": day.isoformat(), "planned_to": next_day}
    )
    # A repeating to-do is one thing on a list: one row per series (its earliest
    # open occurrence), not every materialized day.
    overdue = await client.get(
        "/api/tasks", params={"overdue_on": day.isoformat(), "collapse_series": True}
    )
    tasks = await client.get("/api/tasks", params={"collapse_series": True})

    schedule = [
        {
            "event_id": e["id"],
            "title": e["title"],
            "start_at": e["start_at"],
            "end_at": e["end_at"],
            "task_id": e["task_id"],
            "done": e["completed_at"] is not None,
        }
        for e in events
    ]

    def _task_summary(t: dict) -> dict:
        due = t.get("due_date")
        return {
            "task_id": t["id"],
            "name": t["name"],
            "status": t["status"],
            "priority": t["priority"],
            "planned_date": t.get("planned_date"),
            "planned_time": t.get("planned_time"),
            "due_date": due,
            "past_due": due is not None and due < day.isoformat() and t["status"] != "done",
        }

    open_tasks = [t for t in tasks if t["status"] in _OPEN_TASK_STATUSES]
    return {
        "date": day.isoformat(),
        "schedule": schedule,
        "tasks_today": [_task_summary(t) for t in planned_today],
        "overdue": [_task_summary(t) for t in overdue],
        "open_tasks": [_task_summary(t) for t in open_tasks],
    }
