"""Where a plan meets the to-do list and the calendar.

Every task and card is changed and removed through the task and event services —
never by writing their rows here — so plan cards are ordinary task cards and
whatever those services guarantee (tag checks, external push-back, the card-merge
rules) holds for them too. The only columns written directly are the plan-owned
ones the task API does not take: `plan_id`, `planned_time`, `result`.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Plan, Task
from app.models.event import EventKind, EventSource
from app.models.plan import PlanOutcome, PlanStatus
from app.models.task import TaskStatus
from app.schemas.event import EventCreate, EventUpdate
from app.schemas.plan import FinishIn, PlanTaskUpdate, ScheduleIn
from app.schemas.task import TaskUpdate
from app.services import events as event_service
from app.services import plan_progress
from app.services import routines as routine_service
from app.services import tasks as task_service
from app.services.plans import (
    InvalidPlan,
    PlanClosed,
    compute_progress,
    is_archived_undone,
    list_plan_tasks,
    load_facts,
    require_open,
)


class MissingTime(Exception):
    """Tasks that cannot be placed because neither they nor the request say when."""

    def __init__(self, task_ids: list[int]) -> None:
        self.task_ids = task_ids
        super().__init__(f"these sessions have no time — give a default time: {task_ids}")


def _midnight(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time())


async def ensure_routine(session: AsyncSession, user_id: int, days: Iterable[date]) -> None:
    """Materialize the routine for a week before a card lands on an empty day in it.

    Materialization skips any day that already holds an event, and a week is only
    materialized on read while nothing starts in it. A plan card placed first
    would make its day — or, in an untouched week, the whole week — count as
    occupied, and the routine would never arrive there. Past weeks are history
    and are left alone, exactly as `calendar.get_week` leaves them.
    """
    this_monday, _ = routine_service.week_bounds(date.today())
    wanted: dict[date, set[date]] = defaultdict(set)
    for day in days:
        monday, _ = routine_service.week_bounds(day)
        if monday >= this_monday:
            wanted[monday].add(day)

    for monday, target_days in sorted(wanted.items()):
        rows = await event_service.list_events(
            session, user_id, start=_midnight(monday), end=_midnight(monday + timedelta(days=7))
        )
        started = {event.start_at.date() for event in rows}
        if not target_days - started:
            continue  # every target day already has something; the card changes nothing
        try:
            await routine_service.materialize_week(session, monday, user_id)
        except routine_service.NoActiveRoutine:
            return  # no routine at all, so no week needs one


async def card_of(session: AsyncSession, task_id: int, user_id: int) -> Event | None:
    """A task's card: its earliest kind="task" event."""
    stmt = (
        select(Event)
        .where(
            Event.task_id == task_id,
            Event.user_id == user_id,
            Event.kind == EventKind.TASK,
        )
        .order_by(Event.start_at, Event.id)
    )
    return (await session.scalars(stmt)).first()


async def _open_cards(session: AsyncSession, task: Task, user_id: int) -> list[Event]:
    cards = await event_service.list_events(session, user_id, task_id=task.id)
    # The card's own completion is read only as a guard: a completed card is
    # history and is never removed or retagged, whatever its task says.
    return [c for c in cards if c.kind == EventKind.TASK and c.completed_at is None]


# ------------------------------------------------------------------ letting go


async def let_go(session: AsyncSession, task: Task, user_id: int) -> int:
    """Take a session off the calendar and the to-do list. Returns cards removed.

    One rule for Skip, remove, Finish and plan delete. A done task is the record
    that the session happened and is never touched. Otherwise its open cards are
    deleted whatever their date — an uncompleted card is a plan, not history —
    and it is archived. It stays linked to its plan; callers that remove it from
    the plan clear `plan_id` themselves.
    """
    if task.completed_at is not None:
        return 0
    # The plan reads a session's day from its card; once the card is gone it
    # reads the due date, so a card dragged to another day leaves its day behind
    # first. A finished plan then still shows the session where it was.
    first = await card_of(session, task.id, user_id)
    if first is not None and task.due_date != first.start_at.date():
        task = await task_service.update_task(
            session, task.id, TaskUpdate(due_date=first.start_at.date()), user_id
        )
    removed = 0
    for card in await _open_cards(session, task, user_id):
        await event_service.delete_event(session, card.id, user_id)
        removed += 1
    if task.status != TaskStatus.ARCHIVED:
        await task_service.archive_task(session, task.id, user_id)
    return removed


# ------------------------------------------------------------- editing a task


_TIME_FIELDS = frozenset({"day", "time", "minutes"})


def _current(task: Task, key: str):
    return {
        "title": task.name,
        "notes": task.notes,
        "day": task.due_date,
        "time": task.planned_time,
        "minutes": task.est_minutes,
        "result": task.result,
        "skipped": is_archived_undone(task),
    }[key]


def _card_slot(card: Event, key: str):
    """The card's own day, start time or length — what the plan page shows."""
    return {
        "day": card.start_at.date(),
        "time": card.start_at.time(),
        "minutes": int((card.end_at - card.start_at).total_seconds() // 60),
    }[key]


def _slot_for(task: Task, plan: Plan, card: Event, changed: set[str]) -> tuple[datetime, datetime]:
    """Where an edited session's card goes: where it already is, with only the
    parts the edit changed replaced. A card dragged on the calendar stays on its
    day when only its time or length is edited.

    A cleared time or length falls back to the plan's default, then to the
    card's own.
    """
    day = task.due_date if "day" in changed and task.due_date else card.start_at.date()
    start_time = card.start_at.time()
    if "time" in changed:
        start_time = task.planned_time or plan.default_start_time or start_time
    minutes = int((card.end_at - card.start_at).total_seconds() // 60)
    if "minutes" in changed:
        minutes = task.est_minutes or plan.default_minutes or minutes
    start = datetime.combine(day, start_time)
    return start, start + timedelta(minutes=minutes)


async def edit_task(
    session: AsyncSession, task: Task, plan: Plan, data: PlanTaskUpdate, user_id: int
) -> Task:
    fields = data.model_dump(exclude_unset=True)
    card = await card_of(session, task.id, user_id)
    # A day, time or length counts as changed when it differs from the task's
    # own value or from where its card actually sits: the card may have been
    # dragged on the calendar, and putting it back is a change.
    changed = {
        key
        for key, value in fields.items()
        if _current(task, key) != value
        or (key in _TIME_FIELDS and card is not None and _card_slot(card, key) != value)
    }

    # Everything that can refuse the edit, before anything is written.
    if plan.status == PlanStatus.DONE and changed - {"result"}:
        raise PlanClosed()
    done = task.completed_at is not None
    if done and changed & _TIME_FIELDS:
        raise InvalidPlan("a finished session's time is fixed")
    if done and "skipped" in changed:
        raise InvalidPlan("a finished session cannot be skipped")

    task_fields = {}
    if "title" in changed:
        task_fields["name"] = fields["title"]
    if "notes" in changed:
        task_fields["notes"] = fields["notes"]
    if "day" in changed:
        task_fields["due_date"] = fields["day"]
    if "minutes" in changed:
        task_fields["est_minutes"] = fields["minutes"]
    if task_fields:
        task = await task_service.update_task(session, task.id, TaskUpdate(**task_fields), user_id)
    if "time" in changed or "result" in changed:
        if "time" in changed:
            task.planned_time = fields["time"]
        if "result" in changed:
            task.result = fields["result"]
        await session.commit()
        await session.refresh(task)

    if changed & _TIME_FIELDS:
        if card is not None:
            start, end = _slot_for(task, plan, card, changed)
            if (start, end) != (card.start_at, card.end_at):
                await ensure_routine(session, user_id, [start.date()])
                card = await event_service.update_event(
                    session, card.id, EventUpdate(start_at=start, end_at=end), user_id
                )
            # The Tasks page groups and flags overdue by the due date, so it
            # follows the card the plan shows.
            if task.due_date != card.start_at.date():
                task = await task_service.update_task(
                    session, task.id, TaskUpdate(due_date=card.start_at.date()), user_id
                )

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


async def remove_task(session: AsyncSession, task: Task, plan: Plan, user_id: int) -> int:
    """Take a session out of the plan. One that happened stays on the Tasks page as
    an ordinary completed task; one that did not is let go of first."""
    require_open(plan)
    removed = await let_go(session, task, user_id)
    task.plan_id = None
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)
    return removed


async def retag(session: AsyncSession, plan: Plan, user_id: int) -> None:
    """Carry a new category to every session that has not happened, and to its
    open cards. Done tasks and completed cards keep theirs: they are history and
    feed past ratios."""
    for task in await list_plan_tasks(session, plan):
        if task.completed_at is not None:
            continue
        if task.tag_ids != plan.tag_ids:
            await task_service.update_task(
                session, task.id, TaskUpdate(tag_ids=list(plan.tag_ids)), user_id
            )
        for card in await _open_cards(session, task, user_id):
            if card.tag_ids != plan.tag_ids:
                await event_service.update_event(
                    session, card.id, EventUpdate(tag_ids=list(plan.tag_ids)), user_id
                )


# ------------------------------------------------------------------ schedule


async def schedule(session: AsyncSession, plan: Plan, data: ScheduleIn, source: EventSource) -> int:
    """Put sessions on the calendar. Returns cards created.

    Idempotent: a session that already has a card, is done, or is skipped is left
    alone, so running it again after a failure only finishes the job.
    """
    require_open(plan)
    tasks, cards, _ = await load_facts(session, plan)
    if data.task_ids is not None:
        foreign = sorted(set(data.task_ids) - {task.id for task in tasks})
        if foreign:
            raise InvalidPlan(f"tasks not in this plan: {foreign}")

    fields = data.model_dump(exclude_unset=True)
    default_start = fields.get("default_start_time", plan.default_start_time)
    default_minutes = fields.get("default_minutes", plan.default_minutes)

    today = date.today()
    eligible = [
        task
        for task in tasks
        if task.completed_at is None
        and not is_archived_undone(task)
        and task.id not in cards
        and task.due_date is not None
    ]
    if data.task_ids is not None:
        wanted = set(data.task_ids)
        todo = [task for task in eligible if task.id in wanted]
    else:
        # A card in the past counts in that week's ratios as time spent, so past
        # sessions are placed only when asked for by name.
        todo = [task for task in eligible if task.due_date >= today]
    untimed = [task.id for task in todo if (task.planned_time or default_start) is None]
    if untimed:
        # Checked before anything — the defaults included — is written.
        raise MissingTime(untimed)

    if "default_start_time" in fields or "default_minutes" in fields:
        plan.default_start_time = default_start
        plan.default_minutes = default_minutes
        plan.updated_at = datetime.now()
        await session.commit()

    await ensure_routine(session, plan.user_id, {task.due_date for task in todo})

    created = 0
    for task in todo:
        start = datetime.combine(task.due_date, task.planned_time or default_start)
        minutes = task.est_minutes or default_minutes or plan_progress.DEFAULT_MINUTES
        await event_service.create_event(
            session,
            EventCreate(
                task_id=task.id,
                title=task.name,
                kind=EventKind.TASK,
                start_at=start,
                end_at=start + timedelta(minutes=minutes),
                tag_ids=list(task.tag_ids),
                notes=task.notes,
                source=source,
            ),
            plan.user_id,
        )
        created += 1

    if created and plan.status == PlanStatus.DRAFT:
        plan.status = PlanStatus.ACTIVE
        await session.commit()
    await session.refresh(plan)
    return created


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

    tasks, _, facts = await load_facts(session, plan)
    # Frozen as of the closing day, with the health it had while it ran.
    plan.closed_on = closed_on
    frozen = plan_progress.snapshot(compute_progress(plan, facts, closed_on))
    plan.closed_on = None

    skipped_ids = [task.id for task in tasks if is_archived_undone(task)]
    releasing = [
        task for task in tasks if task.completed_at is None and not is_archived_undone(task)
    ]
    # Let go first and close last: if this stops halfway the plan is still open,
    # and finishing it again completes the job (letting go is idempotent). A
    # session skipped by archiving it on the Tasks page still has its card, so
    # skipped ones are let go of too; only the others count as released.
    for task in tasks:
        if task.completed_at is None:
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
    """Undo a finish: the sessions it released come back as to-dos (their cards
    stay gone; Put on calendar places the ones still ahead)."""
    if plan.status != PlanStatus.DONE:
        raise InvalidPlan("only a finished plan can be reopened")
    released = set((plan.final or {}).get("released_ids", []))
    tasks, cards, _ = await load_facts(session, plan)
    for task in tasks:
        if task.id in released and is_archived_undone(task):
            await task_service.update_task(
                session, task.id, TaskUpdate(status=TaskStatus.TODO), plan.user_id
            )
    plan.status = PlanStatus.ACTIVE if cards else PlanStatus.DRAFT
    plan.outcome = None
    plan.closed_on = None
    plan.final = None
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def delete_plan(session: AsyncSession, plan: Plan) -> tuple[int, int]:
    """Remove the plan. Open cards go, unfinished tasks are archived, and every
    session that happened stays exactly where it is, as an ordinary task."""
    removed = archived = 0
    for task in await list_plan_tasks(session, plan):
        was_archived = task.status == TaskStatus.ARCHIVED
        removed += await let_go(session, task, plan.user_id)
        if task.completed_at is None and not was_archived:
            archived += 1
        task.plan_id = None
    await session.commit()
    await session.delete(plan)
    await session.commit()
    return removed, archived
