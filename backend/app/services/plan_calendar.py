"""Where a plan meets the to-do list and the calendar.

A session is an ordinary task. It is on the calendar when it has a planned date
(and on the time grid when it also has a planned time); an archived task is not
shown there. So placing, moving, skipping and releasing sessions are all task
edits, made through `task_service` — nothing here creates, moves or deletes an
event. See docs/superpowers/specs/2026-12-02-plans-on-peers.md.

Before a session is placed its day is the task's due date and its time is held
in `plan.unplaced_times`; after, they are the task's planned date and time.
"""

from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Plan, Task
from app.models.plan import PlanOutcome, PlanStatus
from app.models.task import TaskStatus
from app.schemas.plan import FinishIn, PlanTaskUpdate, ScheduleIn
from app.schemas.task import TaskUpdate
from app.services import plan_progress
from app.services import tasks as task_service
from app.services.plans import (
    InvalidPlan,
    PlanClosed,
    compute_progress,
    is_archived_undone,
    is_placed,
    list_plan_tasks,
    load_facts,
    require_open,
    session_day,
    session_time,
)


def _forget_time(plan: Plan, task_id: int) -> None:
    times = dict(plan.unplaced_times or {})
    if times.pop(str(task_id), None) is not None:
        plan.unplaced_times = times


# ------------------------------------------------------------------ letting go


async def let_go(session: AsyncSession, task: Task, user_id: int) -> bool:
    """Take a session off the calendar and the to-do list: archive it. Returns
    whether it was archived now.

    One rule for Skip, remove, Finish and plan delete. A done task is the record
    that the session happened and is never touched. An archived task leaves the
    calendar by itself and keeps its planned date, so Unskip or Reopen puts it
    back where it was. It stays linked to its plan; callers that remove it from
    the plan clear `plan_id` themselves.
    """
    if task.completed_at is not None or task.status == TaskStatus.ARCHIVED:
        return False
    await task_service.archive_task(session, task.id, user_id)
    return True


# ------------------------------------------------------------- editing a task


_TIME_FIELDS = frozenset({"day", "time", "minutes"})


def _shown(task: Task, plan: Plan, key: str):
    """The value the plan page shows, which an edit is compared against."""
    return {
        "title": task.name,
        "notes": task.notes,
        "day": session_day(task),
        "time": session_time(task, plan),
        "minutes": task.est_minutes,
        "result": task.result,
        "skipped": is_archived_undone(task),
    }[key]


async def edit_task(
    session: AsyncSession, task: Task, plan: Plan, data: PlanTaskUpdate, user_id: int
) -> Task:
    fields = data.model_dump(exclude_unset=True)
    changed = {key for key, value in fields.items() if _shown(task, plan, key) != value}

    # Everything that can refuse the edit, before anything is written.
    if plan.status == PlanStatus.DONE and changed - {"result"}:
        raise PlanClosed()
    done = task.completed_at is not None
    if done and changed & _TIME_FIELDS:
        raise InvalidPlan("a finished session's time is fixed")
    if done and "skipped" in changed:
        raise InvalidPlan("a finished session cannot be skipped")

    placed = is_placed(task)
    task_fields = {}
    if "title" in changed:
        task_fields["name"] = fields["title"]
    if "notes" in changed:
        task_fields["notes"] = fields["notes"]
    if "day" in changed:
        # The due date is kept equal to the day the plan shows, so the Tasks page
        # dates a session the way its plan does.
        task_fields["due_date"] = fields["day"]
        if placed:
            task_fields["planned_date"] = fields["day"]
    if "time" in changed and placed:
        task_fields["planned_time"] = fields["time"]
    if "minutes" in changed:
        task_fields["est_minutes"] = fields["minutes"]
    if task_fields:
        task = await task_service.update_task(session, task.id, TaskUpdate(**task_fields), user_id)

    if "time" in changed and not placed:
        times = dict(plan.unplaced_times or {})
        if fields["time"] is None:
            times.pop(str(task.id), None)
        else:
            times[str(task.id)] = fields["time"].isoformat()
        plan.unplaced_times = times
    if "result" in changed:
        task.result = fields["result"]

    if "skipped" in changed:
        if fields["skipped"]:
            await let_go(session, task, user_id)
        else:
            await task_service.update_task(
                session, task.id, TaskUpdate(status=TaskStatus.TODO), user_id
            )
    if changed:
        plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(task)
    return task


async def remove_task(session: AsyncSession, task: Task, plan: Plan, user_id: int) -> None:
    """Take a session out of the plan. One that happened stays on the Tasks page as
    an ordinary completed task; one that did not is let go of first."""
    require_open(plan)
    await let_go(session, task, user_id)
    task.plan_id = None
    _forget_time(plan, task.id)
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def retag(session: AsyncSession, plan: Plan, user_id: int) -> None:
    """Carry a new category to every session that has not happened. Done tasks
    keep theirs: they are history."""
    for task in await list_plan_tasks(session, plan):
        if task.completed_at is None and task.tag_ids != plan.tag_ids:
            await task_service.update_task(
                session, task.id, TaskUpdate(tag_ids=list(plan.tag_ids)), user_id
            )


# ------------------------------------------------------------------ schedule


async def schedule(session: AsyncSession, plan: Plan, data: ScheduleIn) -> int:
    """Put sessions on the calendar by giving them a planned date. Returns how
    many were placed.

    Idempotent: a session already on the calendar, done or skipped is left alone.
    One with no time of its own and no default time goes to the top of its day.
    """
    require_open(plan)
    tasks = await list_plan_tasks(session, plan)
    if data.task_ids is not None:
        foreign = sorted(set(data.task_ids) - {task.id for task in tasks})
        if foreign:
            raise InvalidPlan(f"tasks not in this plan: {foreign}")

    fields = data.model_dump(exclude_unset=True)
    default_start = fields.get("default_start_time", plan.default_start_time)
    default_minutes = fields.get("default_minutes", plan.default_minutes)
    if "default_start_time" in fields or "default_minutes" in fields:
        plan.default_start_time = default_start
        plan.default_minutes = default_minutes

    today = date.today()
    eligible = [
        task
        for task in tasks
        if task.completed_at is None
        and not is_archived_undone(task)
        and not is_placed(task)
        and task.due_date is not None
    ]
    if data.task_ids is not None:
        wanted = set(data.task_ids)
        todo = [task for task in eligible if task.id in wanted]
    else:
        # Sessions already past are placed only when asked for by name: they
        # would land on the calendar as overdue.
        todo = [task for task in eligible if task.due_date >= today]

    for task in todo:
        await task_service.update_task(
            session,
            task.id,
            TaskUpdate(
                planned_date=task.due_date,
                planned_time=session_time(task, plan) or default_start,
                est_minutes=task.est_minutes or default_minutes,
            ),
            plan.user_id,
        )
        _forget_time(plan, task.id)

    if todo and plan.status == PlanStatus.DRAFT:
        plan.status = PlanStatus.ACTIVE
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)
    return len(todo)


# ------------------------------------------------------ finish, reopen, delete


async def finish(session: AsyncSession, plan: Plan, data: FinishIn) -> None:
    """Close the plan: grade its criteria, freeze its numbers, and release every
    session that did not happen so no overdue to-dos are left behind."""
    require_open(plan)
    known = {c["id"] for c in plan.criteria}
    graded = {grade.id: grade for grade in data.criteria}
    unknown = sorted(graded.keys() - known)
    if unknown:
        raise InvalidPlan(f"no criteria with ids {unknown} in this plan")
    ungraded = known - graded.keys()
    if ungraded and data.outcome != PlanOutcome.DROPPED:
        raise InvalidPlan("grade every criterion, or finish the plan as dropped")

    closed_on = data.closed_on or date.today()
    if closed_on > date.today():
        raise InvalidPlan("a plan cannot be finished on a day that has not come yet")

    tasks, facts = await load_facts(session, plan)
    # Frozen as of the closing day, with the health it had while it ran.
    plan.closed_on = closed_on
    frozen = plan_progress.snapshot(compute_progress(plan, facts, closed_on))
    plan.closed_on = None

    skipped_ids = [task.id for task in tasks if is_archived_undone(task)]
    releasing = [
        task for task in tasks if task.completed_at is None and not is_archived_undone(task)
    ]
    # Let go first and close last: if this stops halfway the plan is still open,
    # and finishing it again completes the job (letting go is idempotent).
    for task in releasing:
        await let_go(session, task, plan.user_id)

    plan.criteria = [
        {**c, "result": graded[c["id"]].result, "actual": graded[c["id"]].actual}
        if c["id"] in graded
        else c
        for c in plan.criteria
    ]
    plan.outcome = data.outcome
    plan.retro = data.retro
    plan.final = {
        **frozen,
        "skipped_ids": skipped_ids,
        "released_ids": [task.id for task in releasing],
    }
    plan.closed_on = closed_on
    plan.status = PlanStatus.DONE
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def reopen(session: AsyncSession, plan: Plan) -> None:
    """Undo a finish: the sessions it released come back as to-dos, on the
    calendar where they were planned."""
    if plan.status != PlanStatus.DONE:
        raise InvalidPlan("only a finished plan can be reopened")
    released = set((plan.final or {}).get("released_ids", []))
    tasks = await list_plan_tasks(session, plan)
    for task in tasks:
        if task.id in released and is_archived_undone(task):
            await task_service.update_task(
                session, task.id, TaskUpdate(status=TaskStatus.TODO), plan.user_id
            )
    plan.status = PlanStatus.ACTIVE if any(is_placed(t) for t in tasks) else PlanStatus.DRAFT
    plan.outcome = None
    plan.closed_on = None
    plan.final = None
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def delete_plan(session: AsyncSession, plan: Plan) -> tuple[int, int]:
    """Remove the plan. Sessions that did not happen are archived, which also
    takes them off the calendar; every session that happened stays exactly where
    it is, as an ordinary task. Returns (sessions taken off the calendar, archived)."""
    off_calendar = archived = 0
    for task in await list_plan_tasks(session, plan):
        placed = is_placed(task)
        if await let_go(session, task, plan.user_id):
            archived += 1
            off_calendar += placed
        task.plan_id = None
    await session.commit()
    await session.delete(plan)
    await session.commit()
    return off_calendar, archived
