"""avery_plans and avery_plan_tasks: goals carried from a draft to an accomplishment.

A plan holds leveled goals, success criteria, optional phases and day notes. Its
sessions are ordinary to-dos (tasks) from the moment they are added; putting the
plan on the calendar gives each one a planned date (and time). What happened
lives on those tasks, and the plan reads it back.

Routes (see app/routers/plans.py): `/api/plans` for the plan and its actions,
`/api/plans/{id}/tasks` and `/api/plans/{id}/checkins` to add to a plan, and
`/api/plan-tasks/{task_id}` / `/api/plan-checkins/{id}` to change or remove one.
Only integer ids ever go into a path; goal, phase and criterion ids, days and
times travel in JSON bodies and are validated before any request is sent.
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
    "list", "get", "create", "update", "delete", "schedule",
    "check_in", "update_check_in", "delete_check_in", "finish", "reopen",
)
_TASK_ACTIONS = ("create", "update", "delete")

_PLAN_CLEARABLE = frozenset({"start_date", "end_date", "default_start_time", "default_minutes"})
_TASK_CLEARABLE = frozenset({"time", "minutes"})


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


def _check_task(task: dict, where: str) -> None:
    if "day" in task:
        _day(task["day"], f"{where}.day")
    if task.get("time") is not None:
        _require_hhmm(task["time"], f"{where}.time")


def _check_note(note: dict, where: str) -> None:
    if "day" in note:
        _day(note["day"], f"{where}.day")


def _check_phase(phase: dict, where: str) -> None:
    for key in ("start_date", "end_date"):
        if key in phase:
            _day(phase[key], f"{where}.{key}")


def _criteria_body(criteria: list[str | dict]) -> list[dict]:
    return [{"text": c} if isinstance(c, str) else c for c in criteria]


def _goals_body(goals: list[str | dict]) -> list[dict]:
    return [{"text": g, "level": 1} if isinstance(g, str) else g for g in goals]


@mcp.tool()
async def avery_plans(
    action: Annotated[str, Field(description=f"One of: {', '.join(_PLAN_ACTIONS)}.")],
    plan_id: Annotated[int | None, Field(description="Which plan. Required for every action except list and create.")] = None,
    checkin_id: Annotated[int | None, Field(description="Which check-in. Required for update_check_in and delete_check_in.")] = None,
    title: Annotated[str | None, Field(description='What the plan is called, e.g. "马拉松备赛". Required on create.')] = None,
    description: Annotated[str | None, Field(description="What the plan is about and why it matters, in the user's words.")] = None,
    goals: Annotated[list[str | dict] | None, Field(description='[{"text", "level": 1|2|3}] in display order; a bare string is a level-1 goal. Send an existing goal\'s "id" to keep it. Level is a tag, not nesting.')] = None,
    start_date: Annotated[str | None, Field(description='First day, "YYYY-MM-DD".')] = None,
    end_date: Annotated[str | None, Field(description='Target day, "YYYY-MM-DD".')] = None,
    tag_ids: Annotated[list[int] | None, Field(description="Category ids from avery_tags. Every session that is not done carries them; changing them retags those sessions.")] = None,
    default_start_time: Annotated[str | None, Field(description='schedule: "HH:MM" for sessions that have no time of their own.')] = None,
    default_minutes: Annotated[int | None, Field(description="schedule: length in minutes for sessions that have none of their own.")] = None,
    criteria: Annotated[list[str | dict] | None, Field(description='create/update: success criteria, each a sentence (or {"id", "text"} to keep an existing one). finish: grades, [{"id", "result": "met"|"missed", "actual"}].')] = None,
    phases: Annotated[list[dict] | None, Field(description='[{"name", "theme", "start_date", "end_date"}], days "YYYY-MM-DD", no overlaps. Send an existing phase\'s "id" to keep it.')] = None,
    day_notes: Annotated[list[dict] | None, Field(description='[{"day" "YYYY-MM-DD", "text"}] — a line on a day that is not a to-do, e.g. "Rest day". Send an existing note\'s "id" to keep it.')] = None,
    tasks: Annotated[list[dict] | None, Field(description='create only: the sessions, [{"title", "notes", "day" "YYYY-MM-DD", "time" "HH:MM", "minutes"}]. Each becomes a to-do at once (not yet on the calendar).')] = None,
    status: Annotated[str | None, Field(description='create only: "done" logs an accomplishment that never ran as a plan here (needs outcome; no tasks).')] = None,
    outcome: Annotated[str | None, Field(description='"achieved", "partial", "missed" or "dropped". finish, or create with status="done".')] = None,
    retro: Annotated[str | None, Field(description="The retrospective.")] = None,
    closed_on: Annotated[str | None, Field(description='The day it finished, "YYYY-MM-DD". Defaults to today.')] = None,
    task_ids: Annotated[list[int] | None, Field(description="schedule: only these sessions (the only way to place a past one). Without it, every session from today on.")] = None,
    day: Annotated[str | None, Field(description='check_in: the check-in\'s day, "YYYY-MM-DD". Defaults to today.')] = None,
    note: Annotated[str | None, Field(description="check_in / update_check_in: how it is going.")] = None,
    decision: Annotated[str | None, Field(description='check_in / update_check_in: "continue", "adjust" or "drop". Required for check_in.')] = None,
    clear: Annotated[list[str] | None, Field(description="update only: fields to empty. Allowed: start_date, end_date, default_start_time, default_minutes.")] = None,
) -> object:
    """Create, read, change, schedule, check in on, finish and delete plans.

    A plan is a set of goals (each tagged level 1, 2 or 3), success criteria,
    optional phases (named date ranges such as "W01 · build baseline"), day
    notes ("Rest day") and sessions. Draft a whole plan in one create call with
    goals, criteria, phases, day_notes and tasks inline.

    Each session in `tasks` becomes a to-do straight away, carrying the plan's
    category, but NOTHING goes on the calendar until action="schedule". Call it
    only when the user asks to put the plan (or some sessions) on the calendar;
    it gives each session a planned date and time — its own time, else
    default_start_time; with neither it sits at the top of its day. Sessions
    dated before today are left off unless named in task_ids — placed with a
    time, a past session counts as time spent that week.

    Progress comes back on every read: per session a state (planned, scheduled,
    done, missed, skipped) and per plan the counts, adherence and health.
    Completing a session is done on its to-do (avery_tasks update
    status="done"), not here.

    finish grades every criterion (unless outcome is "dropped"), freezes the
    numbers and releases the sessions that did not happen; the plan then
    appears among the user's accomplishments. reopen brings them back. delete
    removes the plan but never a finished session.

    Args:
        action: One of list, get, create, update, delete, schedule, check_in,
            update_check_in, delete_check_in, finish, reopen.
        plan_id: Which plan.
        checkin_id: Which check-in, for update_check_in / delete_check_in.
        title: The plan's name. Required on create.
        description: What it is about.
        goals: Leveled goals.
        start_date: First day.
        end_date: Target day.
        tag_ids: Category ids.
        default_start_time: schedule, time for sessions without one.
        default_minutes: schedule, length for sessions without one.
        criteria: Success criteria (create/update) or grades (finish).
        phases: Named date ranges.
        day_notes: Lines on days that are not to-dos.
        tasks: Sessions, create only.
        status: "done" on create logs an accomplishment.
        outcome: How it ended.
        retro: The retrospective.
        closed_on: The day it finished.
        task_ids: schedule only these sessions.
        day: the check-in's day.
        note: check-in note.
        decision: check-in decision.
        clear: fields to empty on update.
    """
    _check_action(action, _PLAN_ACTIONS, "avery_plans")

    for value, name in (
        (start_date, "start_date"), (end_date, "end_date"), (closed_on, "closed_on"),
        (day, "day"),
    ):
        if value is not None:
            _require_bare_day(value, name)
    if default_start_time is not None:
        _require_hhmm(default_start_time, "default_start_time")
    for index, phase in enumerate(phases or ()):
        _check_phase(phase, f"phases[{index}]")
    for index, task in enumerate(tasks or ()):
        _check_task(task, f"tasks[{index}]")
    for index, note_ in enumerate(day_notes or ()):
        _check_note(note_, f"day_notes[{index}]")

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
            "title": title, "description": description,
            "goals": _goals_body(goals) if goals is not None else None,
            "start_date": start_date, "end_date": end_date, "tag_ids": tag_ids,
            "default_start_time": default_start_time, "default_minutes": default_minutes,
            "criteria": _criteria_body(criteria) if criteria is not None else None,
            "phases": phases, "day_notes": day_notes, "tasks": tasks,
            "status": status, "outcome": outcome, "retro": retro, "closed_on": closed_on,
        })
        return await client.post("/api/plans", json=body)

    if action == "update":
        body = _omit_none({
            "title": title, "description": description,
            "goals": _goals_body(goals) if goals is not None else None,
            "start_date": start_date, "end_date": end_date, "tag_ids": tag_ids,
            "default_start_time": default_start_time, "default_minutes": default_minutes,
            "criteria": _criteria_body(criteria) if criteria is not None else None,
            "phases": phases, "day_notes": day_notes, "retro": retro,
        })
        return await client.patch(
            f"/api/plans/{plan_id}", json=_apply_clear(body, clear, _PLAN_CLEARABLE)
        )

    if action == "delete":
        return await client.delete(f"/api/plans/{plan_id}")

    if action == "schedule":
        body = _omit_none({
            "task_ids": task_ids,
            "default_start_time": default_start_time, "default_minutes": default_minutes,
        })
        return await client.post(f"/api/plans/{plan_id}/schedule", json=body)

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
async def avery_plan_tasks(
    action: Annotated[str, Field(description=f"One of: {', '.join(_TASK_ACTIONS)}.")],
    plan_id: Annotated[int | None, Field(description="Which plan to add to. Required for create.")] = None,
    task_id: Annotated[int | None, Field(description="Which session (its task id). Required for update, delete.")] = None,
    tasks: Annotated[list[dict] | None, Field(description="create: several sessions at once, each shaped like the single-session fields below.")] = None,
    title: Annotated[str | None, Field(description="What the session is. Required to create one.")] = None,
    notes: Annotated[str | None, Field(description="The one-line target, e.g. \"conversational pace, about 6:20/km\".")] = None,
    day: Annotated[str | None, Field(description='The planned day, "YYYY-MM-DD". Required to create one.')] = None,
    time: Annotated[str | None, Field(description='"HH:MM", used when it is put on the calendar.')] = None,
    minutes: Annotated[int | None, Field(description="Length in minutes.")] = None,
    result: Annotated[str | None, Field(description='update: what actually happened, e.g. "21:40 · avg HR 152".')] = None,
    skipped: Annotated[bool | None, Field(description="update: true skips the session (the to-do is archived, which also takes it off the calendar); false brings it back.")] = None,
    clear: Annotated[list[str] | None, Field(description="update only: fields to empty. Allowed: time, minutes.")] = None,
) -> object:
    """Add, change and remove the sessions inside a plan. Each one is a to-do.

    There is no list action: a plan's sessions come back in avery_plans get,
    each with its state and where it actually sits on the calendar.

    Editing a session that is already on the calendar moves it there too. A
    finished session's day and time are fixed, but its
    result can always be recorded. delete takes the session out of the plan; a
    finished one stays on the user's to-do list as completed.

    Args:
        action: One of create, update, delete.
        plan_id: Which plan, for create.
        task_id: Which session, for update and delete.
        tasks: Several sessions to create at once.
        title: What the session is.
        notes: The target.
        day: The planned day.
        time: "HH:MM".
        minutes: Length in minutes.
        result: What happened.
        skipped: Skip or unskip.
        clear: Fields to empty on update.
    """
    _check_action(action, _TASK_ACTIONS, "avery_plan_tasks")

    if day is not None:
        _require_bare_day(day, "day")
    if time is not None:
        _require_hhmm(time, "time")
    for index, task in enumerate(tasks or ()):
        _check_task(task, f"tasks[{index}]")

    fields = _omit_none({
        "title": title, "notes": notes, "day": day, "time": time, "minutes": minutes,
    })

    if action == "create":
        _require(plan_id, "plan_id", action)
        if tasks is None:
            _require(title, "title", action)
            _require(day, "day", action)
        body = tasks if tasks is not None else fields
        return await _get_client().post(f"/api/plans/{plan_id}/tasks", json=body)

    _require(task_id, "task_id", action)

    if action == "update":
        body = {**fields, **_omit_none({"result": result, "skipped": skipped})}
        return await _get_client().patch(
            f"/api/plan-tasks/{task_id}", json=_apply_clear(body, clear, _TASK_CLEARABLE)
        )

    await _get_client().delete(f"/api/plan-tasks/{task_id}")
    return {"deleted": task_id}
