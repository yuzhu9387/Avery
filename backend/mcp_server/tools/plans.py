"""avery_plans and avery_plan_items: goals carried from a draft to an accomplishment.

A plan owns what was *planned* — success criteria, phases, and dated items.
Putting it on the calendar turns each session into an ordinary to-do with a
calendar card; what *happened* lives on those, and the plan reads it back.

Routes (see app/routers/plans.py): `/api/plans` for the plan and its actions,
`/api/plans/{id}/items` and `/api/plans/{id}/checkins` to add to a plan, and
`/api/plan-items/{id}` / `/api/plan-checkins/{id}` to change or remove one.
Only integer ids ever go into a path; phase and criterion ids, days and times
travel in JSON bodies and are validated before any request is sent.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.shared import (
    _check_action,
    _get_client,
    _omit_none,
    _require_bare_day,
    _require_hhmm,
    mcp,
)

_PLAN_ACTIONS = (
    "list", "get", "create", "update", "delete", "schedule", "shift",
    "check_in", "update_check_in", "delete_check_in", "finish", "reopen",
)
_ITEM_ACTIONS = ("create", "update", "delete")

_PLAN_CLEARABLE = frozenset({"start_date", "end_date", "default_start_time", "default_minutes"})
_ITEM_CLEARABLE = frozenset({"start_time", "duration_minutes"})


def _require(value: Any, name: str, action: str) -> Any:
    if value is None:
        raise ValueError(f"action {action!r} requires {name}.")
    return value


def _apply_clear(body: dict, clear: list[str] | None, allowed: frozenset[str]) -> dict:
    """Turn `clear` into explicit nulls. Unset parameters are dropped before
    sending, so without this an optional field could never be emptied."""
    for name in clear or ():
        if name not in allowed:
            raise ValueError(
                f"{name!r} cannot be cleared. Clearable: {', '.join(sorted(allowed))}."
            )
        if name in body:
            raise ValueError(f"{name!r} is both set and cleared in the same call.")
        body[name] = None
    return body


def _day(value: Any, where: str) -> None:
    # Nested values are untyped, so a number or null must be refused here in
    # the same clear terms as a malformed string, not surface as a TypeError.
    if not isinstance(value, str):
        raise ValueError(f'{where}={value!r} is not a day. Use "YYYY-MM-DD".')
    _require_bare_day(value, where)


def _check_item(item: dict, where: str) -> None:
    if "day" in item:
        _day(item["day"], f"{where}.day")
    if item.get("start_time") is not None:
        _require_hhmm(item["start_time"], f"{where}.start_time")


def _check_phase(phase: dict, where: str) -> None:
    for key in ("start_date", "end_date"):
        if key in phase:
            _day(phase[key], f"{where}.{key}")


def _criteria_body(criteria: list[str | dict]) -> list[dict]:
    return [{"text": c} if isinstance(c, str) else c for c in criteria]


@mcp.tool()
async def avery_plans(
    action: Annotated[str, Field(description=f"One of: {', '.join(_PLAN_ACTIONS)}.")],
    plan_id: Annotated[int | None, Field(description="Which plan. Required for every action except list and create.")] = None,
    checkin_id: Annotated[int | None, Field(description="Which check-in. Required for update_check_in and delete_check_in.")] = None,
    title: Annotated[str | None, Field(description='What the plan is called, e.g. "马拉松备赛". Required on create.')] = None,
    goal: Annotated[str | None, Field(description="What done means, in the user's words.")] = None,
    why: Annotated[str | None, Field(description="Why the user wants it.")] = None,
    start_date: Annotated[str | None, Field(description='First day, "YYYY-MM-DD".')] = None,
    end_date: Annotated[str | None, Field(description='Target day, "YYYY-MM-DD".')] = None,
    tag_ids: Annotated[list[int] | None, Field(description="Category ids from avery_tags; every to-do the plan creates gets them.")] = None,
    default_start_time: Annotated[str | None, Field(description='"HH:MM" used for items that have no time of their own.')] = None,
    default_minutes: Annotated[int | None, Field(description="Length in minutes for items that have none of their own.")] = None,
    criteria: Annotated[list[str | dict] | None, Field(description='create/update: success criteria, each a sentence (or {"id", "text"} to keep an existing one). finish: grades, [{"id", "result": "met"|"missed", "actual"}].')] = None,
    phases: Annotated[list[dict] | None, Field(description='[{"name", "theme", "start_date", "end_date"}], days "YYYY-MM-DD", no overlaps. Send an existing phase\'s "id" to keep it.')] = None,
    items: Annotated[list[dict] | None, Field(description='create only: [{"day", "title", "label", "detail", "start_time" "HH:MM", "duration_minutes", "kind": "session"|"rest", "sort_order"}]. A session needs a title.')] = None,
    status: Annotated[str | None, Field(description='create only: "done" logs an accomplishment that never ran as a plan here (needs outcome; no items).')] = None,
    outcome: Annotated[str | None, Field(description='"achieved", "partial", "missed" or "dropped". finish, or create with status="done".')] = None,
    retro: Annotated[str | None, Field(description="The retrospective.")] = None,
    closed_on: Annotated[str | None, Field(description='The day it finished, "YYYY-MM-DD". Defaults to today.')] = None,
    phase_id: Annotated[str | None, Field(description="schedule: only this phase.")] = None,
    item_ids: Annotated[list[int] | None, Field(description="schedule: only these items (the only way to place a past session).")] = None,
    days: Annotated[int | None, Field(description="shift: how many days later, 1-365. Required for shift.")] = None,
    from_day: Annotated[str | None, Field(description='shift: move everything not done from this day on, "YYYY-MM-DD". Defaults to today.')] = None,
    day: Annotated[str | None, Field(description='check_in: the check-in\'s day, "YYYY-MM-DD". Defaults to today.')] = None,
    note: Annotated[str | None, Field(description="check_in / update_check_in: how it is going.")] = None,
    decision: Annotated[str | None, Field(description='check_in / update_check_in: "continue", "adjust", "shift" or "drop". Required for check_in.')] = None,
    clear: Annotated[list[str] | None, Field(description="update only: fields to empty. Allowed: start_date, end_date, default_start_time, default_minutes.")] = None,
) -> object:
    """Create, read, change, schedule, check in on, finish and delete plans.

    A plan is a goal with success criteria, optional phases (named date ranges
    such as "W01 · build baseline") and dated items (one session or rest day
    each). Draft a whole plan in one create call with criteria, phases and
    items inline.

    Creating a plan puts NOTHING on the calendar. It is a draft the user
    reviews and edits in the app. Call action="schedule" only when the user
    asks to put the plan (or a phase, or some items) on the calendar; it turns
    each session into a to-do with a calendar card, and needs a time for each
    item (its own, or default_start_time). Sessions dated before today are left
    off unless named in item_ids — a card in the past counts as time spent.

    Progress comes back on every read: per item a state (planned, scheduled,
    done, missed, skipped, rest) and per plan the counts, adherence and health.
    Completing a session is done on its calendar card (avery_events complete)
    or its to-do (avery_tasks update status="done"), not here.

    shift moves everything not yet done from a day on by N days, cards
    included. finish grades every criterion (unless outcome is "dropped"),
    freezes the numbers and removes the cards of sessions that did not happen;
    the plan then appears among the user's accomplishments. delete removes the
    plan but never a finished session.

    Args:
        action: One of list, get, create, update, delete, schedule, shift,
            check_in, update_check_in, delete_check_in, finish, reopen.
        plan_id: Which plan.
        checkin_id: Which check-in, for update_check_in / delete_check_in.
        title: The plan's name. Required on create.
        goal: What done means.
        why: Why it matters.
        start_date: First day.
        end_date: Target day.
        tag_ids: Category ids.
        default_start_time: Time for items without one.
        default_minutes: Length for items without one.
        criteria: Success criteria (create/update) or grades (finish).
        phases: Named date ranges.
        items: Sessions and rest days, create only.
        status: "done" on create logs an accomplishment.
        outcome: How it ended.
        retro: The retrospective.
        closed_on: The day it finished.
        phase_id: schedule only this phase.
        item_ids: schedule only these items.
        days: shift by this many days.
        from_day: shift from this day on.
        day: the check-in's day.
        note: check-in note.
        decision: check-in decision.
        clear: fields to empty on update.
    """
    _check_action(action, _PLAN_ACTIONS, "avery_plans")

    for value, name in (
        (start_date, "start_date"), (end_date, "end_date"), (closed_on, "closed_on"),
        (from_day, "from_day"), (day, "day"),
    ):
        if value is not None:
            _require_bare_day(value, name)
    if default_start_time is not None:
        _require_hhmm(default_start_time, "default_start_time")
    for index, phase in enumerate(phases or ()):
        _check_phase(phase, f"phases[{index}]")
    for index, item in enumerate(items or ()):
        _check_item(item, f"items[{index}]")

    if action in ("update_check_in", "delete_check_in"):
        _require(checkin_id, "checkin_id", action)
    elif action not in ("list", "create"):
        _require(plan_id, "plan_id", action)

    client = _get_client()

    if action == "list":
        return await client.get("/api/plans")

    if action == "get":
        return await client.get(f"/api/plans/{plan_id}")

    if action == "create":
        _require(title, "title", action)
        body = _omit_none({
            "title": title, "goal": goal, "why": why,
            "start_date": start_date, "end_date": end_date, "tag_ids": tag_ids,
            "default_start_time": default_start_time, "default_minutes": default_minutes,
            "criteria": _criteria_body(criteria) if criteria is not None else None,
            "phases": phases, "items": items, "status": status, "outcome": outcome,
            "retro": retro, "closed_on": closed_on,
        })
        return await client.post("/api/plans", json=body)

    if action == "update":
        body = _omit_none({
            "title": title, "goal": goal, "why": why,
            "start_date": start_date, "end_date": end_date, "tag_ids": tag_ids,
            "default_start_time": default_start_time, "default_minutes": default_minutes,
            "criteria": _criteria_body(criteria) if criteria is not None else None,
            "phases": phases, "retro": retro,
        })
        return await client.patch(
            f"/api/plans/{plan_id}", json=_apply_clear(body, clear, _PLAN_CLEARABLE)
        )

    if action == "delete":
        return await client.delete(f"/api/plans/{plan_id}")

    if action == "schedule":
        body = _omit_none({
            "phase_id": phase_id, "item_ids": item_ids,
            "default_start_time": default_start_time, "default_minutes": default_minutes,
        })
        return await client.post(f"/api/plans/{plan_id}/schedule", json=body)

    if action == "shift":
        _require(days, "days", action)
        body = _omit_none({"days": days, "from_day": from_day})
        return await client.post(f"/api/plans/{plan_id}/shift", json=body)

    if action == "check_in":
        _require(decision, "decision", action)
        body = _omit_none({"note": note, "decision": decision, "day": day})
        return await client.post(f"/api/plans/{plan_id}/checkins", json=body)

    if action == "update_check_in":
        body = _omit_none({"note": note, "decision": decision})
        return await client.patch(f"/api/plan-checkins/{checkin_id}", json=body)

    if action == "delete_check_in":
        await client.delete(f"/api/plan-checkins/{checkin_id}")
        return {"deleted": checkin_id}

    if action == "finish":
        _require(outcome, "outcome", action)
        body = _omit_none({
            "outcome": outcome, "criteria": criteria, "retro": retro, "closed_on": closed_on,
        })
        return await client.post(f"/api/plans/{plan_id}/finish", json=body)

    return await client.post(f"/api/plans/{plan_id}/reopen")


@mcp.tool()
async def avery_plan_items(
    action: Annotated[str, Field(description=f"One of: {', '.join(_ITEM_ACTIONS)}.")],
    plan_id: Annotated[int | None, Field(description="Which plan to add to. Required for create.")] = None,
    item_id: Annotated[int | None, Field(description="Which item. Required for update, delete.")] = None,
    items: Annotated[list[dict] | None, Field(description="create: several items at once, each shaped like the single-item fields below.")] = None,
    day: Annotated[str | None, Field(description='The planned day, "YYYY-MM-DD". Required to create one item.')] = None,
    start_time: Annotated[str | None, Field(description='"HH:MM".')] = None,
    duration_minutes: Annotated[int | None, Field(description="Length in minutes.")] = None,
    kind: Annotated[str | None, Field(description='"session" (default) or "rest".')] = None,
    label: Annotated[str | None, Field(description='The chip, e.g. "训练跑" or "strength".')] = None,
    title: Annotated[str | None, Field(description="What the session is. Required for a session.")] = None,
    detail: Annotated[str | None, Field(description="The one-line target.")] = None,
    result: Annotated[str | None, Field(description='update: what actually happened, e.g. "21:40 · avg HR 152".')] = None,
    skipped: Annotated[bool | None, Field(description="update: true skips the session (its calendar card is removed); false brings it back.")] = None,
    sort_order: Annotated[int | None, Field(description="Order among items on the same day.")] = None,
    clear: Annotated[list[str] | None, Field(description="update only: fields to empty. Allowed: start_time, duration_minutes.")] = None,
) -> object:
    """Add, change and remove the sessions and rest days inside a plan.

    There is no list action: a plan's items come back in avery_plans get,
    each with its state and where it actually sits on the calendar.

    Editing a session that is already on the calendar moves or renames its
    calendar card too. A finished session's day and time are fixed, but its
    result can always be recorded.

    Args:
        action: One of create, update, delete.
        plan_id: Which plan, for create.
        item_id: Which item, for update and delete.
        items: Several items to create at once.
        day: The planned day.
        start_time: "HH:MM".
        duration_minutes: Length in minutes.
        kind: "session" or "rest".
        label: The chip text.
        title: What the session is.
        detail: The target.
        result: What happened.
        skipped: Skip or unskip.
        sort_order: Order within the day.
        clear: Fields to empty on update.
    """
    _check_action(action, _ITEM_ACTIONS, "avery_plan_items")

    if day is not None:
        _require_bare_day(day, "day")
    if start_time is not None:
        _require_hhmm(start_time, "start_time")
    for index, item in enumerate(items or ()):
        _check_item(item, f"items[{index}]")

    fields = _omit_none({
        "day": day, "start_time": start_time, "duration_minutes": duration_minutes,
        "kind": kind, "label": label, "title": title, "detail": detail,
        "sort_order": sort_order,
    })

    if action == "create":
        _require(plan_id, "plan_id", action)
        if items is None:
            _require(day, "day", action)
        body = items if items is not None else fields
        return await _get_client().post(f"/api/plans/{plan_id}/items", json=body)

    _require(item_id, "item_id", action)

    if action == "update":
        body = {**fields, **_omit_none({"result": result, "skipped": skipped})}
        return await _get_client().patch(
            f"/api/plan-items/{item_id}", json=_apply_clear(body, clear, _ITEM_CLEARABLE)
        )

    await _get_client().delete(f"/api/plan-items/{item_id}")
    return {"deleted": item_id}
