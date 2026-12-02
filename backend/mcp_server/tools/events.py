"""avery_events: everything that occupies a slot on the calendar."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import (
    _SOURCE_AGENT,
    _check_action,
    _get_client,
    _omit_none,
    _require_naive_local,
    mcp,
)
from mcp_server.repeat_params import (
    REPEAT_DESCRIPTION,
    SCOPE_DESCRIPTION,
    check_scope,
    repeat_body,
    scope_params,
)

_ACTIONS = (
    "list", "get", "create", "update", "delete",
    "move", "complete", "uncomplete", "series", "roll_over",
)


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_events(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ACTIONS)}.")],
    event_id: Annotated[int | None, Field(description="Which event. Required for get, update, delete, move, complete, uncomplete, series.")] = None,
    title: Annotated[str | None, Field(description='What to call this event, e.g. "Dentist appointment". With task_id and no title, the to-do\'s name is copied once.')] = None,
    start_at: Annotated[str | None, Field(description='Naive local start, "YYYY-MM-DDTHH:MM:SS". No "Z", no "+HH:MM".')] = None,
    end_at: Annotated[str | None, Field(description='Naive local end, "YYYY-MM-DDTHH:MM:SS".')] = None,
    tag_ids: Annotated[list[int] | None, Field(description="Category ids from avery_tags.")] = None,
    notes: Annotated[str | None, Field(description="Free text.")] = None,
    task_id: Annotated[int | None, Field(description="Optional: the to-do this time was spent on. Links for hour totals only; does not change the to-do. Omit unless the user explicitly ties them together.")] = None,
    start: Annotated[str | None, Field(description='action="list": window start, naive local.')] = None,
    end: Annotated[str | None, Field(description='action="list": window end, naive local.')] = None,
    repeat: Annotated[dict[str, Any] | None, Field(description=REPEAT_DESCRIPTION)] = None,
    scope: Annotated[str | None, Field(description=SCOPE_DESCRIPTION)] = None,
) -> object:
    """Create, read, change, move, complete and delete calendar events.

    An Event is time on the calendar (a meeting, an appointment, a work
    session); a Task is a thing to do (avery_tasks). They are peers: one never
    creates, renames, completes or re-notes the other. Booking a meeting must
    NOT also put an entry on the to-do list. To put a to-do on the calendar,
    give the to-do a planned date (and time) with avery_tasks -- not this tool.
    task_id here only records which to-do this time was spent on, for hour
    totals.

    delete is permanent and there is no undo. Confirm with the user before
    calling it; to clear a completed slot, prefer leaving it as history.

    Repeating events: pass `repeat` on create to make a series (each
    occurrence is its own event, materialized 8 weeks ahead). Routine and
    synced (Google/Lark) events cannot repeat. On an occurrence, `scope`
    says how far update or delete reaches: "this" (default) changes only
    that occurrence, "following" splits the series there and changes the
    rest, "all" changes every occurrence, past ones included. A time change
    with "following"/"all" keeps each occurrence on its own day; moving to
    another day is "this" only. Completion is never copied. To change the
    pattern itself (days, interval, end date), pass `repeat` on update --
    that always applies to the whole series; {"freq": "none"} stops it from
    this occurrence on. action="series" lists an occurrence's next 10 and
    last 10 siblings.

    Args:
        action: Which operation. One of list, get, create, update, delete,
            move, complete, uncomplete, series. (roll_over moved to
            avery_tasks action="re_plan".)
        event_id: Which event, for the single-event actions.
        title: The event's name.
        start_at: Naive local start time.
        end_at: Naive local end time.
        tag_ids: Category ids.
        notes: Free text.
        task_id: Optional to-do this time was spent on.
        start: Window start for list.
        end: Window end for list.
        repeat: How the event repeats (create), or the series' new rule
            (update); {"freq": "none"} stops it.
        scope: this | following | all, for update and delete on an
            occurrence of a repeating series.
    """
    _check_action(action, _ACTIONS, "avery_events")
    check_scope(scope)
    repeat_given, repeat_spec = repeat_body(repeat)
    client = _get_client()

    if start_at is not None:
        _require_naive_local(start_at, "start_at")
    if end_at is not None:
        _require_naive_local(end_at, "end_at")
    if start is not None:
        _require_naive_local(start, "start")
    if end is not None:
        _require_naive_local(end, "end")

    if action == "list":
        params = _omit_none({"start": start, "end": end})
        return await client.get("/api/events", params=params or None)

    if action == "get":
        _require(event_id, "event_id", action)
        return await client.get(f"/api/events/{event_id}")

    if action == "create":
        _require(start_at, "start_at", action)
        _require(end_at, "end_at", action)
        # Avery's own EventCreate only requires a name when task_id is None --
        # given a task_id, the event's title falls back to that task's name --
        # so this tool must not be stricter than the API it wraps.
        if task_id is None:
            _require(title, "title", action)
        body = _omit_none({
            "title": title,
            "start_at": start_at,
            "end_at": end_at,
            "source": _SOURCE_AGENT,
            "tag_ids": tag_ids,
            "notes": notes,
            "task_id": task_id,
            "repeat": repeat_spec,
        })
        return await client.post("/api/events", json=body)

    if action == "update":
        _require(event_id, "event_id", action)
        body = _omit_none({
            "title": title, "start_at": start_at, "end_at": end_at,
            "tag_ids": tag_ids, "notes": notes,
        })
        if not repeat_given:
            return await client.patch(
                f"/api/events/{event_id}", json=body, params=scope_params(scope)
            )
        updated = None
        if body:
            updated = await client.patch(
                f"/api/events/{event_id}", json=body, params=scope_params(scope)
            )
        change = await client.put(f"/api/events/{event_id}/repeat", json={"repeat": repeat_spec})
        return {"event": updated, "repeat": change} if body else change

    if action == "delete":
        _require(event_id, "event_id", action)
        await client.delete(f"/api/events/{event_id}", params=scope_params(scope))
        return _omit_none({"deleted": event_id, "scope": scope})

    if action == "series":
        _require(event_id, "event_id", action)
        return await client.get(f"/api/events/{event_id}/series")

    if action == "move":
        _require(event_id, "event_id", action)
        _require(start_at, "start_at", action)
        return await client.post(
            f"/api/events/{event_id}/move", json={"start_at": start_at}
        )

    if action in ("complete", "uncomplete"):
        _require(event_id, "event_id", action)
        return await client.post(f"/api/events/{event_id}/{action}")

    raise ValueError(
        'roll_over moved: use avery_tasks action="re_plan" with task_ids and to_date'
    )
