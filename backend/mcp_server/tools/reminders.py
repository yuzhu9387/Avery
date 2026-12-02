"""avery_reminders: in-app alerts about an event or a to-do."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import (
    _check_action,
    _get_client,
    _omit_none,
    _require_naive_local,
    mcp,
)

_ACTIONS = ("list", "get", "create", "update", "delete")


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


@mcp.tool()
async def avery_reminders(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ACTIONS)}.")],
    reminder_id: Annotated[int | None, Field(description="Which reminder. Required for get, update, delete.")] = None,
    task_id: Annotated[int | None, Field(description='The to-do this reminder is about. On create give exactly one of task_id or event_id. action="list": filter to one to-do\'s reminders.')] = None,
    event_id: Annotated[int | None, Field(description='The calendar event this reminder is about (a manual or agent event; routine and Google/Lark events cannot carry reminders). On create give exactly one of task_id or event_id. action="list": filter to one event\'s reminders.')] = None,
    offset_minutes: Annotated[int | None, Field(description='Fire this many minutes before the target starts (0 = at the start). The reminder then follows the target if it moves. On create give exactly one of offset_minutes or remind_at. A to-do needs a planned_date for this (untimed to-dos count back from 09:00 on that day).')] = None,
    remind_at: Annotated[str | None, Field(description='A specific naive local time to fire, "YYYY-MM-DDTHH:MM:SS". No "Z", no "+HH:MM". Never moves. On create give exactly one of remind_at or offset_minutes; on update it turns an offset reminder into a fixed-time one.')] = None,
    channel: Annotated[str | None, Field(description='"inapp", "lark" or "both". Defaults to "inapp". Only in-app is delivered -- see below.')] = None,
    read: Annotated[bool | None, Field(description='action="update" only: true marks the delivered notification read, false marks it unread.')] = None,
    dismissed_at: Annotated[str | None, Field(description="Naive local time the reminder was dismissed (removes it from the notification list). update only. Mutually exclusive with clear_dismissed.")] = None,
    clear_dismissed: Annotated[bool, Field(description='action="update" only: un-dismiss the reminder, putting it back to pending. This is the ONLY way to un-dismiss -- simply omitting dismissed_at leaves the existing dismissal untouched, it does not clear it. Mutually exclusive with dismissed_at.')] = False,
    pending_only: Annotated[bool | None, Field(description='action="list": only reminders not yet sent or dismissed. Defaults to false.')] = None,
) -> object:
    """Create, read, edit and delete reminders about a calendar event or a to-do.

    A reminder targets exactly one thing: pass event_id for a meeting or other
    event (manual or agent-created; routine occurrences and Google/Lark events
    cannot carry reminders), or task_id for a to-do. "Remind me 15 minutes
    before the 3pm meeting" is create with event_id and offset_minutes=15.

    When it fires, either:
      - offset_minutes: that many minutes before the target starts (0 = at
        the start). The target's start is an event's start, a to-do's planned
        date and time, or 09:00 on its planned date when it has no time. The
        reminder follows the target when it is moved, until it has fired. A
        to-do without a planned_date cannot take an offset reminder.
      - remind_at: a fixed naive local time that never moves.
    Give exactly one of them on create. On update, offset_minutes re-anchors
    the reminder and remind_at makes it fixed; never both.

    Delivery is in-app only. A background job sweeps every minute and marks
    due reminders as sent; a sent reminder appears in the notification bell in
    the Avery web app. channel offers "inapp", "lark" or "both", but nothing
    sends Lark notifications today -- every channel behaves as in-app only.
    Do not tell the user a Lark reminder will reach them. Reminders on an
    archived to-do do not fire; reminders on a finished one still do.

    read=True / read=False marks a delivered notification read or unread.
    dismissed_at marks a reminder as dismissed (update only): give it a naive
    local time to record when. To bring a dismissed reminder back to pending,
    call update with clear_dismissed=True instead -- passing dismissed_at
    only ever sets a dismissal time, it never clears one, and simply omitting
    dismissed_at leaves an existing dismissal untouched. Do not pass both
    dismissed_at and clear_dismissed=True in the same call.

    Args:
        action: One of list, get, create, update, delete.
        reminder_id: Which reminder, for the single-reminder actions.
        task_id: The to-do target. Exactly one of task_id/event_id on create;
            filters action="list" when given.
        event_id: The event target. Exactly one of task_id/event_id on create;
            filters action="list" when given.
        offset_minutes: Minutes before the target's start. Follows the target.
        remind_at: Fixed naive local fire time.
        channel: inapp, lark or both (all delivered in-app).
        read: action="update": mark the notification read (true) or unread.
        dismissed_at: Naive local dismissal time. update only.
        clear_dismissed: action="update": un-dismiss the reminder. The only
            way to clear a dismissal -- see above.
        pending_only: action="list": only reminders not yet sent or dismissed.
    """
    _check_action(action, _ACTIONS, "avery_reminders")
    client = _get_client()

    if remind_at is not None:
        _require_naive_local(remind_at, "remind_at")
    if dismissed_at is not None:
        _require_naive_local(dismissed_at, "dismissed_at")

    if action == "list":
        params = _omit_none({"task_id": task_id, "event_id": event_id, "pending_only": pending_only})
        return await client.get("/api/reminders", params=params or None)

    if action == "get":
        _require(reminder_id, "reminder_id", action)
        return await client.get(f"/api/reminders/{reminder_id}")

    if action == "create":
        if (task_id is None) == (event_id is None):
            raise ValueError("action 'create' requires exactly one of task_id or event_id.")
        if (remind_at is None) == (offset_minutes is None):
            raise ValueError("action 'create' requires exactly one of remind_at or offset_minutes.")
        body = _omit_none({
            "task_id": task_id, "event_id": event_id, "remind_at": remind_at,
            "offset_minutes": offset_minutes, "channel": channel,
        })
        return await client.post("/api/reminders", json=body)

    if action == "update":
        _require(reminder_id, "reminder_id", action)
        if clear_dismissed and dismissed_at is not None:
            raise ValueError(
                "dismissed_at and clear_dismissed are mutually exclusive: "
                "dismissed_at sets a dismissal time, clear_dismissed removes one."
            )
        if remind_at is not None and offset_minutes is not None:
            raise ValueError(
                "remind_at and offset_minutes are mutually exclusive: remind_at fixes "
                "the time, offset_minutes counts back from the target's start."
            )
        body = _omit_none({
            "remind_at": remind_at, "offset_minutes": offset_minutes, "channel": channel,
            "dismissed_at": dismissed_at, "read": read,
        })
        if clear_dismissed:
            body["dismissed_at"] = None
        return await client.patch(f"/api/reminders/{reminder_id}", json=body)

    _require(reminder_id, "reminder_id", action)
    await client.delete(f"/api/reminders/{reminder_id}")
    return {"deleted": reminder_id}
