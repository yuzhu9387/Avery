"""avery_tasks: to-dos, with or without a slot on the calendar."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import (
    _check_action,
    _get_client,
    _omit_none,
    _require_bare_day,
    _require_clock_time,
    mcp,
)
from mcp_server.repeat_params import (
    REPEAT_DESCRIPTION,
    SCOPE_DESCRIPTION,
    check_scope,
    repeat_body,
    scope_params,
)

_ACTIONS = ("list", "get", "create", "update", "archive", "stats", "fields", "re_plan", "series")


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_tasks(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ACTIONS)}.")],
    task_id: Annotated[int | None, Field(description="Which to-do. Required for get, update, archive, stats, series.")] = None,
    name: Annotated[str | None, Field(description='What the to-do is, e.g. "Renew passport".')] = None,
    due_date: Annotated[str | None, Field(description='When it is due, a bare day "YYYY-MM-DD" (no time).')] = None,
    status: Annotated[str | None, Field(description='"todo", "doing", "done" or "archived".')] = None,
    priority: Annotated[str | None, Field(description='"low", "normal" or "high".')] = None,
    tag_ids: Annotated[list[int] | None, Field(description="Category ids from avery_tags.")] = None,
    notes: Annotated[str | None, Field(description="Free text.")] = None,
    est_minutes: Annotated[int | None, Field(description="Rough size in minutes.")] = None,
    planned_date: Annotated[str | None, Field(description='The day to do it, "YYYY-MM-DD" -- puts the to-do on the calendar that day. Separate from due_date (the deadline).')] = None,
    planned_time: Annotated[str | None, Field(description='Optional start time on planned_date, "HH:MM" -- gives the to-do a slot of est_minutes (default 30). Needs planned_date.')] = None,
    task_ids: Annotated[list[int] | None, Field(description='action="re_plan": which unfinished to-dos to move.')] = None,
    to_date: Annotated[str | None, Field(description='action="re_plan": the day to move them to, "YYYY-MM-DD".')] = None,
    include_archived: Annotated[bool | None, Field(description='action="list": include archived to-dos. Defaults to false.')] = None,
    all_occurrences: Annotated[bool, Field(description='action="list": list every occurrence of repeating to-dos instead of one per series. Defaults to false.')] = False,
    custom_fields: Annotated[dict[str, Any] | None, Field(description='create/update: custom field values keyed by field id as a string, e.g. {"3": "o_ab"}. Ids come from action="fields". Select values are option ids, not names. null clears a value.')] = None,
    repeat: Annotated[dict[str, Any] | None, Field(description=REPEAT_DESCRIPTION + " A repeating to-do needs planned_date.")] = None,
    scope: Annotated[str | None, Field(description=SCOPE_DESCRIPTION)] = None,
) -> object:
    """Create, read, change and archive to-dos.

    A Task is a thing to do; an Event is time on the calendar (avery_events).
    They are peers: changing or finishing one never changes the other. An
    event may record which to-do its time was spent on (its task_id), for hour
    totals only.

    To put a to-do on the calendar, give it planned_date (and planned_time
    for a slot). A to-do with no planned_date is unscheduled -- that is normal.
    due_date is the deadline and never decides where it shows. re_plan moves
    unfinished to-dos to another day, keeping their times.

    There is no hard delete: action="archive" is the strongest removal Avery
    offers, and it keeps the row so historical hour totals stay honest. Set
    status="done" to complete a to-do; archive is for ones that turned out not
    to matter.

    Repeating to-dos: pass `repeat` (with planned_date, the series start) on
    create. Each occurrence is its own to-do with its own status, so ticking
    Monday's does not tick Tuesday's; they are materialized 8 weeks ahead.
    On an occurrence, `scope` says how far update or archive reaches: "this"
    (default) only that occurrence, "following" splits the series there and
    changes the rest, "all" every occurrence, past ones included. A status
    change is always just that occurrence's. Moving to another planned_date
    is "this" only. To change the pattern itself (days, interval, end date),
    pass `repeat` on update -- that applies to the series from today on
    (the past stays as it was);
    {"freq": "none"} stops it from this occurrence on. Archive with scope
    "all" ends the series. action="series" lists an occurrence's next 10 and
    last 10 siblings (done or missed).

    Custom fields: action="fields" lists the visible custom field definitions
    (id, name, type, and for selects the options with their ids and names).
    To set values on create or update, pass custom_fields keyed by field id as
    a string, e.g. {"3": "o_ab"}. Select values are option ids, not names.
    Setting a key to null clears that value; keys you leave out are unchanged.

    Args:
        action: One of list, get, create, update, archive, stats, fields,
            re_plan, series.
        task_id: Which to-do, for the single-task actions.
        name: What the to-do is.
        due_date: Due day as "YYYY-MM-DD".
        status: todo, doing, done or archived.
        priority: low, normal or high.
        tag_ids: Category ids.
        notes: Free text.
        est_minutes: Rough size in minutes.
        planned_date: The day to do it.
        planned_time: Start time on that day, "HH:MM".
        task_ids: Which to-dos re_plan moves.
        to_date: The day re_plan moves them to.
        include_archived: Whether list includes archived to-dos.
        all_occurrences: Whether list shows every occurrence of a repeating to-do.
        custom_fields: Custom field values keyed by field id (string); select
            values are option ids; null clears a value.
        repeat: How the to-do repeats (create), or the series' new rule
            (update); {"freq": "none"} stops it.
        scope: this | following | all, for update and archive on an
            occurrence of a repeating series.
    """
    _check_action(action, _ACTIONS, "avery_tasks")
    check_scope(scope)
    repeat_given, repeat_spec = repeat_body(repeat)
    client = _get_client()
    if planned_date is not None:
        _require_bare_day(planned_date, "planned_date")
    if planned_time is not None:
        planned_time = _require_clock_time(planned_time, "planned_time")

    if action == "re_plan":
        _require(task_ids, "task_ids", action)
        _require(to_date, "to_date", action)
        _require_bare_day(to_date, "to_date")
        return await client.post(
            "/api/tasks/re-plan", json={"task_ids": task_ids, "to_date": to_date}
        )

    if action == "list":
        # A repeating to-do lists once (its earliest open occurrence) unless every
        # occurrence is asked for.
        params = _omit_none({
            "include_archived": include_archived,
            "collapse_series": not all_occurrences,
        })
        return await client.get("/api/tasks", params=params or None)

    if action == "fields":
        defs = await client.get("/api/task-fields")
        return [
            {
                "id": d["id"], "name": d["name"], "type": d["type"],
                "options": [
                    {"id": o["id"], "name": o["name"]}
                    for o in d.get("options") or [] if not o.get("hidden")
                ],
            }
            for d in defs if not d.get("hidden")
        ]

    if action == "get":
        _require(task_id, "task_id", action)
        return await client.get(f"/api/tasks/{task_id}")

    if action == "stats":
        _require(task_id, "task_id", action)
        return await client.get(f"/api/tasks/{task_id}/stats")

    if action == "series":
        _require(task_id, "task_id", action)
        return await client.get(f"/api/tasks/{task_id}/series")

    if action == "create":
        _require(name, "name", action)
        body = _omit_none({
            "name": name, "due_date": due_date, "status": status,
            "priority": priority, "tag_ids": tag_ids, "notes": notes,
            "est_minutes": est_minutes,
            "planned_date": planned_date, "planned_time": planned_time,
            "custom_fields": custom_fields,
            "repeat": repeat_spec,
        })
        return await client.post("/api/tasks", json=body)

    if action == "update":
        _require(task_id, "task_id", action)
        body = _omit_none({
            "name": name, "due_date": due_date, "status": status,
            "priority": priority, "tag_ids": tag_ids, "notes": notes,
            "est_minutes": est_minutes,
            "planned_date": planned_date, "planned_time": planned_time,
            "custom_fields": custom_fields,
        })
        if not repeat_given:
            return await client.patch(f"/api/tasks/{task_id}", json=body, params=scope_params(scope))
        updated = None
        if body:
            updated = await client.patch(
                f"/api/tasks/{task_id}", json=body, params=scope_params(scope)
            )
        change = await client.put(f"/api/tasks/{task_id}/repeat", json={"repeat": repeat_spec})
        return {"task": updated, "repeat": change} if body else change

    _require(task_id, "task_id", action)
    await client.delete(f"/api/tasks/{task_id}", params=scope_params(scope))
    return _omit_none({"archived": task_id, "scope": scope})
