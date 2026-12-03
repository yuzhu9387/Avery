"""avery_plans and avery_plan_tasks: goals carried from a draft to an accomplishment.

A plan holds leveled goals, success criteria, phases and tasks. Its tasks are
ordinary to-dos from the moment they are added, and a task's day is both its
planned date and its due date, so it is on the calendar straight away. What
happened lives on those tasks and in the plan's check-in log, and the plan
reads it back.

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
    "list", "get", "create", "update", "delete", "start",
    "check_in", "update_check_in", "delete_check_in", "finish", "reopen",
)
_TASK_ACTIONS = ("create", "update", "delete", "link", "unlink")
_CHECKIN_KINDS = ("log", "review")

_PLAN_CLEARABLE = frozenset({"start_date", "end_date"})
_TASK_CLEARABLE = frozenset({"day", "time", "minutes"})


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
    tag_ids: Annotated[list[int] | None, Field(description="Category ids from avery_tags. Every task that is not done carries them; changing them retags those tasks.")] = None,
    criteria: Annotated[list[str | dict] | None, Field(description='create/update: success criteria, each a sentence (or {"id", "text"} to keep an existing one). finish: grades, [{"id", "result": "met"|"missed", "actual"}].')] = None,
    phases: Annotated[list[dict] | None, Field(description='[{"name", "theme", "start_date", "end_date"}], days "YYYY-MM-DD", no overlaps — e.g. Base, Build, Taper. Send an existing phase\'s "id" to keep it.')] = None,
    tasks: Annotated[list[dict] | None, Field(description='create only: the tasks, [{"title", "notes", "day" "YYYY-MM-DD", "time" "HH:MM", "minutes"}]. Each becomes a to-do on the calendar on its day at once.')] = None,
    status: Annotated[str | None, Field(description='create only: "done" logs an accomplishment that never ran as a plan here (needs outcome; no tasks).')] = None,
    outcome: Annotated[str | None, Field(description='"achieved", "partial", "missed" or "dropped". finish, or create with status="done".')] = None,
    retro: Annotated[str | None, Field(description="The retrospective.")] = None,
    closed_on: Annotated[str | None, Field(description='The day it finished, "YYYY-MM-DD". Defaults to today.')] = None,
    kind: Annotated[str | None, Field(description='check_in: "log" records what happened on a day (a workout: distance, time, how it felt) — note only; "review" (the default) is the weekly review — note and decision.')] = None,
    day: Annotated[str | None, Field(description='check_in / update_check_in: the entry\'s day, "YYYY-MM-DD". Defaults to today.')] = None,
    note: Annotated[str | None, Field(description="check_in / update_check_in: what happened (log; required) or how it is going (review).")] = None,
    decision: Annotated[str | None, Field(description='check_in / update_check_in, reviews only: "continue", "adjust" or "drop". Required for a review; never sent with a log.')] = None,
    clear: Annotated[list[str] | None, Field(description="update only: fields to empty. Allowed: start_date, end_date.")] = None,
) -> object:
    """Create, read, change, start, check in on, finish and delete plans.

    A plan is a set of goals (each tagged level 1, 2 or 3), success criteria,
    phases (named date ranges such as "Base", "Build", "Taper") and tasks. Draft
    a whole plan in one create call with goals, criteria, phases and tasks
    inline; give every task a day inside one of the phases.

    Each task in `tasks` becomes a to-do straight away, carrying the plan's
    category. Its day is both its planned date and its due date, so it shows
    on the calendar on that day (at its time, or at the top of the day without
    one) — there is no separate step to put it there. A new plan is a draft;
    action="start" makes it active, after which a task left undone past its
    day counts as missed and weekly reviews fall due.

    Progress comes back on every read: per task a state (planned, done,
    missed, skipped) and per plan the counts, adherence and health.
    Completing a task is done on its to-do (avery_tasks update
    status="done"), not here.

    Check-ins are the plan's log, apart from its tasks: kind="log" records a
    workout or what happened that day; kind="review" is the weekly review,
    with a decision (a "drop" decision is followed by finish with outcome
    "dropped").

    finish grades every criterion (unless outcome is "dropped"), freezes the
    numbers and releases the tasks that did not happen; the plan then
    appears among the user's accomplishments. reopen brings them back. delete
    removes the plan but never a finished task.

    Args:
        action: One of list, get, create, update, delete, start, check_in,
            update_check_in, delete_check_in, finish, reopen.
        plan_id: Which plan.
        checkin_id: Which check-in, for update_check_in / delete_check_in.
        title: The plan's name. Required on create.
        description: What it is about.
        goals: Leveled goals.
        start_date: First day.
        end_date: Target day.
        tag_ids: Category ids.
        criteria: Success criteria (create/update) or grades (finish).
        phases: Named date ranges.
        tasks: Tasks, create only.
        status: "done" on create logs an accomplishment.
        outcome: How it ended.
        retro: The retrospective.
        closed_on: The day it finished.
        kind: check_in, "log" or "review".
        day: the check-in's day.
        note: check-in note.
        decision: a review's decision.
        clear: fields to empty on update.
    """
    _check_action(action, _PLAN_ACTIONS, "avery_plans")

    for value, name in (
        (start_date, "start_date"), (end_date, "end_date"), (closed_on, "closed_on"),
        (day, "day"),
    ):
        if value is not None:
            _require_bare_day(value, name)
    for index, phase in enumerate(phases or ()):
        _check_phase(phase, f"phases[{index}]")
    for index, task in enumerate(tasks or ()):
        _check_task(task, f"tasks[{index}]")
    if kind is not None and kind not in _CHECKIN_KINDS:
        raise ValueError(f'kind={kind!r} is not a check-in kind. Use "log" or "review".')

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
            "criteria": _criteria_body(criteria) if criteria is not None else None,
            "phases": phases, "tasks": tasks,
            "status": status, "outcome": outcome, "retro": retro, "closed_on": closed_on,
        })
        return await client.post("/api/plans", json=body)

    if action == "update":
        body = _omit_none({
            "title": title, "description": description,
            "goals": _goals_body(goals) if goals is not None else None,
            "start_date": start_date, "end_date": end_date, "tag_ids": tag_ids,
            "criteria": _criteria_body(criteria) if criteria is not None else None,
            "phases": phases, "retro": retro,
        })
        return await client.patch(
            f"/api/plans/{plan_id}", json=_apply_clear(body, clear, _PLAN_CLEARABLE)
        )

    if action == "delete":
        return await client.delete(f"/api/plans/{plan_id}")

    if action == "start":
        return await client.post(f"/api/plans/{plan_id}/start")

    if action == "check_in":
        if kind == "log":
            _require(note, "note", "check_in with kind='log'")
            if decision is not None:
                raise ValueError("a log entry has no decision; use kind='review' for the weekly review.")
        else:
            _require(decision, "decision", action)
        body = _omit_none({"kind": kind, "note": note, "decision": decision, "day": day})
        return await client.post(f"/api/plans/{plan_id}/checkins", json=body)

    if action == "update_check_in":
        body = _omit_none({"note": note, "decision": decision, "day": day})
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
    task_id: Annotated[int | None, Field(description="Which task (its task id). Required for update, delete.")] = None,
    task_ids: Annotated[list[int] | None, Field(description="link / unlink: existing to-dos (ids from avery_tasks) to bring into the plan or let go of.")] = None,
    tasks: Annotated[list[dict] | None, Field(description="create: several tasks at once, each shaped like the single-task fields below.")] = None,
    title: Annotated[str | None, Field(description="What the task is. Required to create one.")] = None,
    notes: Annotated[str | None, Field(description="Details, e.g. \"conversational pace, about 6:20/km\".")] = None,
    day: Annotated[str | None, Field(description='The task\'s day, "YYYY-MM-DD" — its planned date and due date together. Required to create one.')] = None,
    time: Annotated[str | None, Field(description='"HH:MM": its start time on the calendar.')] = None,
    minutes: Annotated[int | None, Field(description="Length in minutes.")] = None,
    skipped: Annotated[bool | None, Field(description="update: true skips the task (the to-do is archived, which also takes it off the calendar); false brings it back.")] = None,
    clear: Annotated[list[str] | None, Field(description="update only: fields to empty. Allowed: day (also clears the time), time, minutes.")] = None,
) -> object:
    """Add, change and remove the tasks inside a plan. Each one is a to-do.

    link brings to-dos that already exist (avery_tasks) into a plan as they
    are — done or not, with their history and repeat series; an open one takes
    the plan's category and its planned date becomes its due date too (a due
    date alone becomes its planned date). All or nothing: an id that is not the
    user's, or a task already in another plan, refuses the call. unlink lets
    tasks go from the plan and leaves the to-dos exactly as they are, unlike
    delete, which also archives an unfinished one.

    There is no list action: a plan's tasks come back in avery_plans get,
    each with its state, day and time.

    A task's day is its planned date and its due date at once, so setting or
    moving the day moves it on the calendar and keeps its deadline in step;
    its time is its start time there. Clearing the day takes it off the
    calendar. A finished task's day and time are fixed. delete takes the task
    out of the plan; a finished one stays on the user's to-do list as
    completed. Record how a workout went with avery_plans check_in
    kind="log", not on the task.

    Args:
        action: One of create, update, delete, link, unlink.
        plan_id: Which plan, for create, link and unlink.
        task_id: Which task, for update and delete.
        task_ids: Existing to-dos, for link and unlink.
        tasks: Several tasks to create at once.
        title: What the task is.
        notes: Details.
        day: The task's day.
        time: "HH:MM".
        minutes: Length in minutes.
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

    if action in ("link", "unlink"):
        _require(plan_id, "plan_id", action)
        _require(task_ids, "task_ids", action)
        return await _get_client().post(f"/api/plans/{plan_id}/tasks/{action}", json={"task_ids": task_ids})

    _require(task_id, "task_id", action)

    if action == "update":
        body = {**fields, **_omit_none({"skipped": skipped})}
        return await _get_client().patch(
            f"/api/plan-tasks/{task_id}", json=_apply_clear(body, clear, _TASK_CLEARABLE)
        )

    await _get_client().delete(f"/api/plan-tasks/{task_id}")
    return {"deleted": task_id}
