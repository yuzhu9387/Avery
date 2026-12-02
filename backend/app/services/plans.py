"""Plans: the plan row, its goals, criteria, phases and day notes, its check-ins,
and how its tasks read back.

A plan's sessions are ordinary tasks (`Task.plan_id`). Creating one belongs
here; placing, moving and releasing them is `plan_calendar`. `plan_progress`
works out what the facts mean on a given day.

Where a session's values live (see 2026-12-02-plans-on-peers.md): its day is the
task's due date until it is on the calendar and its planned date after; its time
is held in `plan.unplaced_times` until then and is the task's planned time after.
"""

import secrets
from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Plan, PlanCheckin, Task
from app.models.plan import PlanStatus
from app.models.task import TaskStatus
from app.schemas.plan import CheckinIn, CheckinUpdate, PlanCreate, PlanTaskIn, PlanUpdate
from app.schemas.task import TaskCreate
from app.services import plan_progress
from app.services import tags as tag_service
from app.services import tasks as task_service


class PlanClosed(Exception):
    """Raised when a finished plan is asked to change shape. Reopen it first."""


class InvalidPlan(ValueError):
    """Raised for a plan that parses but does not make sense."""


# Fields that change what the plan *is*, as opposed to how it is described.
# A finished plan keeps its words editable and its structure frozen.
_STRUCTURAL_FIELDS = frozenset(
    {
        "phases",
        "day_notes",
        "start_date",
        "end_date",
        "tag_ids",
        "default_start_time",
        "default_minutes",
    }
)


def _new_id(taken: set[str]) -> str:
    while True:
        candidate = secrets.token_hex(4)
        if candidate not in taken:
            return candidate


def merge_ids(existing: list[dict], incoming: list[dict]) -> list[dict]:
    """Give every incoming entry an id, keeping the ones that name an existing entry.

    A criterion's grade and an in-place edit both refer to an entry by id, so an
    edit that rewords or reorders entries must not silently turn one into a
    different one. An id the client made up — or one that was dropped earlier —
    is not honoured: it gets a fresh id, never a recycled one.
    """
    known = {entry["id"] for entry in existing}
    taken = set(known) | {e["id"] for e in incoming if e.get("id")}
    merged: list[dict] = []
    used: set[str] = set()
    for entry in incoming:
        entry = dict(entry)
        current = entry.get("id")
        if not current or current not in known or current in used:
            current = _new_id(taken)
            taken.add(current)
        used.add(current)
        entry["id"] = current
        merged.append(entry)
    return merged


def validate_phases(phases: list[dict]) -> None:
    """Phases are date ranges that group sessions, so "the phase containing this
    day" must be one phase or none."""
    spans = []
    for phase in phases:
        start = date.fromisoformat(phase["start_date"])
        end = date.fromisoformat(phase["end_date"])
        if end < start:
            raise InvalidPlan(f"phase {phase['name']!r} ends before it starts")
        spans.append((start, end, phase["name"]))
    spans.sort()
    for (_, prev_end, prev_name), (start, _, name) in zip(spans, spans[1:]):
        if start <= prev_end:
            raise InvalidPlan(f"phases {prev_name!r} and {name!r} overlap")


def _dicts(entries) -> list[dict]:
    return [entry.model_dump(mode="json") for entry in entries]


async def list_plans(session: AsyncSession, user_id: int) -> list[Plan]:
    stmt = (
        select(Plan)
        .where(Plan.user_id == user_id)
        .order_by(Plan.created_at.desc(), Plan.id.desc())
    )
    return list((await session.scalars(stmt)).all())


async def get_plan(session: AsyncSession, plan_id: int, user_id: int) -> Plan | None:
    """Another user's plan is indistinguishable from no plan at all."""
    stmt = select(Plan).where(Plan.id == plan_id, Plan.user_id == user_id)
    return (await session.scalars(stmt)).first()


def require_open(plan: Plan) -> None:
    if plan.status == PlanStatus.DONE:
        raise PlanClosed()


async def new_tasks(session: AsyncSession, plan: Plan, items: list[PlanTaskIn]) -> list[Task]:
    """Each session becomes a task at once, carrying the plan's category, with its
    day as the due date. It is not on the calendar until Put on calendar gives it
    a planned date; its time waits on the plan until then."""
    require_open(plan)
    created: list[Task] = []
    for item in items:
        task = await task_service.create_task(
            session,
            TaskCreate(
                name=item.title,
                notes=item.notes,
                tag_ids=list(plan.tag_ids),
                due_date=item.day,
                est_minutes=item.minutes,
            ),
            plan.user_id,
        )
        # A plan-owned column, which the task API neither shows nor takes.
        task.plan_id = plan.id
        created.append(task)
    await session.flush()
    times = dict(plan.unplaced_times or {})
    for task, item in zip(created, items):
        if item.time is not None:
            times[str(task.id)] = item.time.isoformat()
    plan.unplaced_times = times
    plan.updated_at = datetime.now()
    await session.commit()
    for task in created:
        await session.refresh(task)
    return created


async def create_plan(session: AsyncSession, data: PlanCreate, user_id: int) -> Plan:
    await tag_service.assert_tags_exist(session, data.tag_ids, user_id)
    phases = merge_ids([], _dicts(data.phases))
    validate_phases(phases)

    plan = Plan(
        user_id=user_id,
        title=data.title,
        description=data.description,
        status=PlanStatus.DONE if data.status == "done" else PlanStatus.DRAFT,
        outcome=data.outcome,
        start_date=data.start_date,
        end_date=data.end_date,
        tag_ids=list(data.tag_ids),
        default_start_time=data.default_start_time,
        default_minutes=data.default_minutes,
        goals=merge_ids([], _dicts(data.goals)),
        criteria=merge_ids([], _dicts(data.criteria)),
        phases=phases,
        day_notes=merge_ids([], _dicts(data.day_notes)),
        retro=data.retro,
    )
    if plan.status == PlanStatus.DONE:
        plan.closed_on = data.closed_on or date.today()
        if plan.closed_on > date.today():
            raise InvalidPlan("an accomplishment cannot be finished on a day that has not come yet")
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    if data.tasks:
        await new_tasks(session, plan, data.tasks)
        await session.refresh(plan)
    return plan


async def update_plan(
    session: AsyncSession, plan_id: int, data: PlanUpdate, user_id: int
) -> Plan | None:
    plan = await get_plan(session, plan_id, user_id)
    if plan is None:
        return None
    # Top-level fields as sent; list entries dumped whole, so a nested default
    # (a goal sent without a level) is filled in rather than dropped.
    fields = {key: getattr(data, key) for key in data.model_fields_set}
    for key in ("goals", "criteria", "phases", "day_notes"):
        if key in fields:
            fields[key] = _dicts(fields[key])

    # Everything is validated against the prospective values before the row is
    # touched — a failed check must not leave a dirty object in a shared session.
    if plan.status == PlanStatus.DONE and _STRUCTURAL_FIELDS & fields.keys():
        raise PlanClosed()
    if "tag_ids" in fields:
        await tag_service.assert_tags_exist(session, fields["tag_ids"], user_id)
    if "phases" in fields:
        fields["phases"] = merge_ids(plan.phases, fields["phases"])
        validate_phases(fields["phases"])
    for key in ("goals", "criteria", "day_notes"):
        if key in fields:
            fields[key] = merge_ids(getattr(plan, key), fields[key])

    for key, value in fields.items():
        setattr(plan, key, value)
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)
    return plan


# ------------------------------------------------------------------ plan tasks


async def list_plan_tasks(session: AsyncSession, plan: Plan) -> list[Task]:
    stmt = (
        select(Task)
        .where(Task.plan_id == plan.id, Task.user_id == plan.user_id)
        .order_by(Task.id)
    )
    return list((await session.scalars(stmt)).all())


async def get_plan_task(session: AsyncSession, task_id: int, user_id: int) -> tuple[Task, Plan] | None:
    """A task in one of the user's plans. Another user's task, or a task in no
    plan, is indistinguishable from no task at all."""
    stmt = (
        select(Task, Plan)
        .join(Plan, Task.plan_id == Plan.id)
        .where(Task.id == task_id, Task.user_id == user_id, Plan.user_id == user_id)
    )
    row = (await session.execute(stmt)).first()
    return (row[0], row[1]) if row is not None else None


def is_archived_undone(task: Task) -> bool:
    return task.status == TaskStatus.ARCHIVED and task.completed_at is None


def is_skipped(task: Task, plan: Plan) -> bool:
    """Archived without being done reads as skipped while the plan is open — so
    archiving a session on the Tasks page skips it. A finished plan remembers
    which of its archived tasks were skipped and which the finish released."""
    if not is_archived_undone(task):
        return False
    if plan.status == PlanStatus.DONE and plan.final:
        return task.id not in set(plan.final.get("released_ids", []))
    return True


def is_placed(task: Task) -> bool:
    """Given a place on the calendar: it has a planned date. (Archived, it is
    kept off the calendar but keeps that place for Unskip or Reopen.)"""
    return task.planned_date is not None


def session_day(task: Task) -> date | None:
    return task.planned_date if is_placed(task) else task.due_date


def session_time(task: Task, plan: Plan) -> time | None:
    if is_placed(task):
        return task.planned_time
    held = (plan.unplaced_times or {}).get(str(task.id))
    return time.fromisoformat(held) if held else None


def facts_for(task: Task, plan: Plan) -> plan_progress.TaskFacts:
    return plan_progress.TaskFacts(
        id=task.id,
        day=session_day(task),
        time=session_time(task, plan),
        minutes=task.est_minutes,
        done=task.completed_at is not None,
        skipped=is_skipped(task, plan),
        # What the calendar shows: placed, and not archived.
        on_calendar=is_placed(task) and task.status != TaskStatus.ARCHIVED,
    )


async def load_facts(
    session: AsyncSession, plan: Plan, tasks: list[Task] | None = None
) -> tuple[list[Task], dict[int, plan_progress.TaskFacts]]:
    """The plan's tasks and the facts `plan_progress` reads: one query."""
    if tasks is None:
        tasks = await list_plan_tasks(session, plan)
    return tasks, {task.id: facts_for(task, plan) for task in tasks}


def as_of_for(plan: Plan, today: date | None) -> date:
    """A finished plan is read as of the day it closed, so it stops collecting
    missed sessions afterwards."""
    if plan.status == PlanStatus.DONE and plan.closed_on is not None:
        return plan.closed_on
    return today or date.today()


def _start_for_check_ins(plan: Plan, facts: dict[int, plan_progress.TaskFacts]) -> date | None:
    if plan.start_date is not None:
        return plan.start_date
    days = [fact.day for fact in facts.values() if fact.day is not None]
    return min(days, default=None)


def compute_progress(
    plan: Plan, facts: dict[int, plan_progress.TaskFacts], today: date | None
) -> dict:
    as_of = as_of_for(plan, today)
    prog = plan_progress.progress(list(facts.values()), plan.status, as_of, plan.phases)
    prog["health"] = plan_progress.health(prog["adherence"], plan.status)
    prog["check_in_due"] = plan_progress.check_in_due(
        plan.status,
        plan.phases,
        [c.day for c in plan.checkins],
        _start_for_check_ins(plan, facts),
        as_of,
    )
    if plan.status == PlanStatus.DONE and plan.final:
        # The frozen numbers win: a finished plan reads the same next year.
        for key in ("total", "done", "skipped", "due", "missed", "adherence"):
            prog[key] = plan.final[key]
    return prog


def task_payload(
    task: Task, plan: Plan, fact: plan_progress.TaskFacts, today: date | None
) -> dict:
    day, start, end = plan_progress.effective_slot(
        fact, plan.default_start_time, plan.default_minutes
    )
    return {
        "id": task.id,
        "plan_id": plan.id,
        "title": task.name,
        "notes": task.notes,
        "day": fact.day,
        "time": fact.time,
        "minutes": task.est_minutes,
        "result": task.result,
        "on_calendar": fact.on_calendar,
        "state": plan_progress.task_state(fact, plan.status, as_of_for(plan, today)),
        "effective_day": day,
        "effective_start": start,
        "effective_end": end,
        "completed_at": task.completed_at,
    }


async def tasks_payload(
    session: AsyncSession, plan: Plan, tasks: list[Task], today: date | None = None
) -> list[dict]:
    _, facts = await load_facts(session, plan, tasks)
    return [task_payload(t, plan, facts[t.id], today) for t in tasks]


def _plan_fields(plan: Plan, task_count: int) -> dict:
    return {
        "id": plan.id,
        "title": plan.title,
        "description": plan.description,
        "status": plan.status,
        "outcome": plan.outcome,
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "closed_on": plan.closed_on,
        "tag_ids": plan.tag_ids,
        "default_start_time": plan.default_start_time,
        "default_minutes": plan.default_minutes,
        "goals": plan.goals,
        "criteria": plan.criteria,
        "phases": plan.phases,
        "day_notes": plan.day_notes,
        "retro": plan.retro,
        "final": plan.final,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
        "task_count": task_count,
    }


async def plan_payload(
    session: AsyncSession, plan: Plan, today: date | None = None, *, detail: bool = False
) -> dict:
    """The plan as the API returns it, with its progress as of `today`."""
    tasks, facts = await load_facts(session, plan)
    payload = {
        **_plan_fields(plan, len(tasks)),
        "progress": compute_progress(plan, facts, today),
    }
    if detail:
        payload["tasks"] = [task_payload(t, plan, facts[t.id], today) for t in tasks]
        payload["checkins"] = list(plan.checkins)
    return payload


# ------------------------------------------------------------------ check-ins


async def add_checkin(session: AsyncSession, plan: Plan, data: CheckinIn) -> PlanCheckin:
    require_open(plan)
    _, facts = await load_facts(session, plan)
    frozen = plan_progress.snapshot(compute_progress(plan, facts, None))
    checkin = PlanCheckin(
        plan_id=plan.id,
        day=data.day or date.today(),
        note=data.note,
        decision=data.decision,
        snapshot=frozen,
    )
    session.add(checkin)
    await session.commit()
    await session.refresh(checkin)
    await session.refresh(plan)
    return checkin


async def get_checkin(session: AsyncSession, checkin_id: int, user_id: int) -> PlanCheckin | None:
    stmt = (
        select(PlanCheckin)
        .join(Plan, PlanCheckin.plan_id == Plan.id)
        .where(PlanCheckin.id == checkin_id, Plan.user_id == user_id)
    )
    return (await session.scalars(stmt)).first()


async def update_checkin(
    session: AsyncSession, checkin: PlanCheckin, data: CheckinUpdate
) -> PlanCheckin:
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(checkin, key, value)
    await session.commit()
    await session.refresh(checkin)
    return checkin


async def delete_checkin(session: AsyncSession, checkin: PlanCheckin) -> None:
    plan = await session.get(Plan, checkin.plan_id)
    await session.delete(checkin)
    await session.commit()
    await session.refresh(plan)
