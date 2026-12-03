"""What a plan does to its tasks: edit, skip, remove and recategorize them, and
release or restore them when the plan finishes, reopens or is deleted.

A plan task is an ordinary task. It is on the calendar when it has a day (its
planned date, kept equal to its due date), and an archived task is shown
nowhere. So every change here is a task edit made through `task_service` —
nothing creates, moves or deletes an event.
"""

from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Plan, Task
from app.models.plan import PlanOutcome, PlanStatus
from app.models.task import TaskStatus
from app.schemas.plan import FinishIn, PlanTaskUpdate
from app.schemas.task import TaskUpdate
from app.services import plan_progress
from app.services import tasks as task_service
from app.services.plans import (
    InvalidPlan,
    PlanClosed,
    compute_progress,
    is_archived_undone,
    list_plan_tasks,
    load_facts,
    require_open,
    task_day,
)


# ------------------------------------------------------------------ letting go


async def let_go(session: AsyncSession, task: Task, user_id: int) -> bool:
    """Take a task off the calendar and the to-do list: archive it. Returns
    whether it was archived now.

    One rule for Skip, remove, Finish and plan delete. A done task is the record
    that it happened and is never touched. An archived task leaves the calendar
    by itself and keeps its day, so Unskip or Reopen puts it back where it was.
    It stays linked to its plan; callers that remove it from the plan clear
    `plan_id` themselves.
    """
    if task.completed_at is not None or task.status == TaskStatus.ARCHIVED:
        return False
    await task_service.archive_task(session, task.id, user_id)
    return True


# ------------------------------------------------------------- editing a task


_DAY_FIELDS = frozenset({"day", "time", "minutes"})


def _shown(task: Task, key: str):
    """The value the plan page shows, which an edit is compared against."""
    return {
        "title": task.name,
        "notes": task.notes,
        "day": task_day(task),
        "time": task.planned_time,
        "minutes": task.est_minutes,
        "skipped": is_archived_undone(task),
    }[key]


async def edit_task(
    session: AsyncSession, task: Task, plan: Plan, data: PlanTaskUpdate, user_id: int
) -> Task:
    """Title and notes are the task's own. A new day is written to its planned date
    and its due date together; a time to its planned time (a time needs a day,
    and clearing the day clears the time); minutes to its length."""
    fields = data.model_dump(exclude_unset=True)
    changed = {key for key, value in fields.items() if _shown(task, key) != value}

    # Everything that can refuse the edit, before anything is written.
    if plan.status == PlanStatus.DONE and changed:
        raise PlanClosed()
    done = task.completed_at is not None
    if done and changed & _DAY_FIELDS:
        raise InvalidPlan("a finished task's day and time are fixed")
    if done and "skipped" in changed:
        raise InvalidPlan("a finished task cannot be skipped")
    day = fields["day"] if "day" in changed else task_day(task)
    start = fields["time"] if "time" in changed else task.planned_time
    if day is None and start is not None:
        if "time" in changed:
            raise InvalidPlan("give the task a day before a time")
        start = None

    task_fields = {}
    if "title" in changed:
        task_fields["name"] = fields["title"]
    if "notes" in changed:
        task_fields["notes"] = fields["notes"]
    if "day" in changed:
        # One day for the calendar and the deadline.
        task_fields.update(planned_date=day, due_date=day, planned_time=start)
    elif "time" in changed:
        task_fields.update(planned_date=day, planned_time=start)
    if "minutes" in changed:
        task_fields["est_minutes"] = fields["minutes"]
    if task_fields:
        task = await task_service.update_task(session, task.id, TaskUpdate(**task_fields), user_id)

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
    """Take a task out of the plan. One that happened stays on the Tasks page as
    an ordinary completed task; one that did not is let go of first."""
    require_open(plan)
    await let_go(session, task, user_id)
    task.plan_id = None
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def retag(session: AsyncSession, plan: Plan, user_id: int) -> None:
    """Carry a new category to every task that has not happened. Done tasks keep
    theirs: they are history."""
    for task in await list_plan_tasks(session, plan):
        if task.completed_at is None and task.tag_ids != plan.tag_ids:
            await task_service.update_task(
                session, task.id, TaskUpdate(tag_ids=list(plan.tag_ids)), user_id
            )


# ------------------------------------------------------ finish, reopen, delete


async def finish(session: AsyncSession, plan: Plan, data: FinishIn) -> None:
    """Close the plan: grade its criteria, freeze its numbers, and release every
    task that did not happen so no overdue to-dos are left behind."""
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
    """Undo a finish: the tasks it released come back as to-dos, on their days.
    A plan with tasks runs again; one without (a logged accomplishment) goes
    back to being a draft."""
    if plan.status != PlanStatus.DONE:
        raise InvalidPlan("only a finished plan can be reopened")
    released = set((plan.final or {}).get("released_ids", []))
    tasks = await list_plan_tasks(session, plan)
    for task in tasks:
        if task.id in released and is_archived_undone(task):
            await task_service.update_task(
                session, task.id, TaskUpdate(status=TaskStatus.TODO), plan.user_id
            )
    plan.status = PlanStatus.ACTIVE if tasks else PlanStatus.DRAFT
    plan.outcome = None
    plan.closed_on = None
    plan.final = None
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def delete_plan(session: AsyncSession, plan: Plan) -> int:
    """Remove the plan. Tasks that did not happen are archived, which also takes
    them off the calendar; every task that happened stays exactly where it is,
    as an ordinary task. Returns how many were archived."""
    archived = 0
    for task in await list_plan_tasks(session, plan):
        archived += await let_go(session, task, plan.user_id)
        task.plan_id = None
    await session.commit()
    await session.delete(plan)
    await session.commit()
    return archived
