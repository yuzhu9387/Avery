"""avery_reminders: alerts that fire against a to-do, never a calendar slot."""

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
    task_id: Annotated[int | None, Field(description='The to-do this reminder attaches to. Required on create. action="list": filter to one to-do\'s reminders.')] = None,
    remind_at: Annotated[str | None, Field(description='Naive local time to fire, "YYYY-MM-DDTHH:MM:SS". No "Z", no "+HH:MM". Required on create.')] = None,
    channel: Annotated[str | None, Field(description='"inapp", "lark" or "both". Defaults to "inapp" on create. See warning below.')] = None,
    dismissed_at: Annotated[str | None, Field(description="Naive local time the reminder was dismissed. update only. Mutually exclusive with clear_dismissed.")] = None,
    clear_dismissed: Annotated[bool, Field(description='action="update" only: un-dismiss the reminder, putting it back to pending. This is the ONLY way to un-dismiss -- simply omitting dismissed_at leaves the existing dismissal untouched, it does not clear it. Mutually exclusive with dismissed_at.')] = False,
    pending_only: Annotated[bool | None, Field(description='action="list": only reminders not yet sent or dismissed. Defaults to false.')] = None,
) -> object:
    """Create, read, edit and delete reminders that fire against a to-do.

    Reminders attach to to-dos, never to calendar slots: task_id is required
    on create and there is no event_id. A model asked to "remind me about
    this meeting" must attach the reminder to a to-do for it, not to the
    calendar event -- if no matching to-do exists yet, create one with
    avery_tasks first. A background job sweeps every 15 minutes and marks
    due reminders as sent.

    channel offers "inapp", "lark" or "both", but nothing sends Lark
    notifications today -- every channel behaves as in-app only regardless of
    what is chosen. Do not tell the user a Lark reminder will reach them;
    say it will show up in-app.

    dismissed_at marks a reminder as dismissed (update only): give it a naive
    local time to record when. To bring a dismissed reminder back to pending,
    call update with clear_dismissed=True instead -- passing dismissed_at
    only ever sets a dismissal time, it never clears one, and simply omitting
    dismissed_at leaves an existing dismissal untouched. Do not pass both
    dismissed_at and clear_dismissed=True in the same call.

    Args:
        action: One of list, get, create, update, delete.
        reminder_id: Which reminder, for the single-reminder actions.
        task_id: The to-do this reminder attaches to. Required on create;
            filters action="list" when given.
        remind_at: Naive local fire time. Required on create.
        channel: inapp, lark or both.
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
        params = _omit_none({"task_id": task_id, "pending_only": pending_only})
        return await client.get("/api/reminders", params=params or None)

    if action == "get":
        _require(reminder_id, "reminder_id", action)
        return await client.get(f"/api/reminders/{reminder_id}")

    if action == "create":
        _require(task_id, "task_id", action)
        _require(remind_at, "remind_at", action)
        body = _omit_none({"task_id": task_id, "remind_at": remind_at, "channel": channel})
        return await client.post("/api/reminders", json=body)

    if action == "update":
        _require(reminder_id, "reminder_id", action)
        if clear_dismissed and dismissed_at is not None:
            raise ValueError(
                "dismissed_at and clear_dismissed are mutually exclusive: "
                "dismissed_at sets a dismissal time, clear_dismissed removes one."
            )
        body = _omit_none({
            "remind_at": remind_at, "channel": channel, "dismissed_at": dismissed_at,
        })
        if clear_dismissed:
            body["dismissed_at"] = None
        return await client.patch(f"/api/reminders/{reminder_id}", json=body)

    _require(reminder_id, "reminder_id", action)
    await client.delete(f"/api/reminders/{reminder_id}")
    return {"deleted": reminder_id}
