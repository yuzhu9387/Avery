"""Where a plan meets the calendar.

Every task and card is created, changed and removed through the task and event
services — never by writing rows here — so plan cards are ordinary task cards
and whatever those services guarantee (tag checks, external push-back, the
card-merge rules once they land) holds for them too.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Plan, PlanItem, Task
from app.models.event import EventKind, EventSource
from app.models.plan import ItemKind, PlanOutcome, PlanStatus
from app.models.task import TaskStatus
from app.schemas.event import EventCreate, EventUpdate
from app.schemas.plan import FinishIn, ItemUpdate, ScheduleIn
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import events as event_service
from app.services import plan_progress
from app.services import routines as routine_service
from app.services import tasks as task_service
from app.services.plans import (
    InvalidPlan,
    PlanClosed,
    check_item_update,
    compute_progress,
    is_live,
    load_facts,
)


class MissingTime(Exception):
    """Items that cannot be placed because neither they nor the plan say when."""

    def __init__(self, item_ids: list[int]) -> None:
        self.item_ids = item_ids
        super().__init__(f"items have no time: {item_ids}")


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


async def sync_due_date(session: AsyncSession, task: Task, card: Event, user_id: int) -> None:
    """Nothing else moves a task's due date when its card moves, and the Tasks page
    groups and flags overdue by it."""
    due = card.end_at.date()
    if task.due_date != due:
        await task_service.update_task(session, task.id, TaskUpdate(due_date=due), user_id)


def _in_scope(item: PlanItem, plan: Plan, data: ScheduleIn) -> bool:
    if data.item_ids is not None:
        return item.id in data.item_ids
    if data.phase_id is not None:
        return plan_progress.phase_for(item.day, plan.phases) == data.phase_id
    return True


async def schedule(
    session: AsyncSession, plan: Plan, data: ScheduleIn, source: EventSource
) -> int:
    """Put the plan's unplaced sessions on the calendar. Returns cards created.

    Idempotent: an item that already has a card, or whose task is done, is left
    alone, so running it again after a failure only finishes the job.
    """
    if plan.status == PlanStatus.DONE:
        raise PlanClosed()
    if data.phase_id is not None and not any(p["id"] == data.phase_id for p in plan.phases):
        raise InvalidPlan(f"no phase {data.phase_id!r} in this plan")
    if data.item_ids is not None:
        foreign = sorted(set(data.item_ids) - {item.id for item in plan.items})
        if foreign:
            raise InvalidPlan(f"items not in this plan: {foreign}")

    fields = data.model_dump(exclude_unset=True)
    default_start = fields.get("default_start_time", plan.default_start_time)
    default_minutes = fields.get("default_minutes", plan.default_minutes)

    facts = await load_facts(session, plan)
    today = date.today()
    todo = [
        item
        for item in plan.items
        if item.kind == ItemKind.SESSION
        and not item.skipped
        and not facts[item.id].task_done
        and facts[item.id].card_start is None
        and _in_scope(item, plan, data)
        # A card in the past counts in that week's ratios as time spent, so past
        # sessions are placed only when asked for by name.
        and (item.day >= today or data.item_ids is not None)
    ]
    untimed = [item.id for item in todo if (item.start_time or default_start) is None]
    if untimed:
        # Checked before anything — the defaults included — is written.
        raise MissingTime(untimed)

    if "default_start_time" in fields or "default_minutes" in fields:
        plan.default_start_time = default_start
        plan.default_minutes = default_minutes
        plan.updated_at = datetime.now()
        await session.commit()

    await ensure_routine(session, plan.user_id, {item.day for item in todo})

    created = 0
    for item in todo:
        start_time = item.start_time or default_start
        minutes = item.duration_minutes or default_minutes or plan_progress.DEFAULT_MINUTES
        start = datetime.combine(item.day, start_time)
        end = start + timedelta(minutes=minutes)

        # The Task first, linked to the item before the card exists, so a failure
        # in between leaves an item a re-run can see and finish — not an orphan
        # to-do that a re-run would duplicate.
        task = (
            await task_service.get_task(session, item.task_id, plan.user_id)
            if item.task_id is not None
            else None
        )
        if not is_live(task):
            if task is not None:
                # Archived on the Tasks page without being done: release it
                # properly first, so its old card does not stay behind next to
                # the new one.
                await let_go(session, item, plan.user_id)
            task = await task_service.create_task(
                session,
                TaskCreate(
                    name=item.title,
                    notes=item.detail,
                    tag_ids=list(plan.tag_ids),
                    due_date=end.date(),
                ),
                plan.user_id,
            )
            item.task_id = task.id
            await session.commit()

        card = await event_service.create_event(
            session,
            EventCreate(
                task_id=task.id,
                title=item.title,
                kind=EventKind.TASK,
                start_at=start,
                end_at=end,
                tag_ids=list(plan.tag_ids),
                notes=item.detail,
                source=source,
            ),
            plan.user_id,
        )
        await sync_due_date(session, task, card, plan.user_id)
        created += 1

    if created and plan.status == PlanStatus.DRAFT:
        plan.status = PlanStatus.ACTIVE
        await session.commit()
    await session.refresh(plan)
    return created


# ------------------------------------------------------------------ letting go


async def let_go(session: AsyncSession, item: PlanItem, user_id: int) -> tuple[int, int]:
    """Release an item's task. Returns (cards removed, tasks archived).

    One rule for Skip, item delete, Finish and plan delete. A done task is the
    record that the session happened and is never touched. Otherwise its open
    cards are deleted whatever their date — an uncompleted card is a plan, not
    history — the task is archived, and the item forgets it.
    """
    if item.task_id is None:
        return 0, 0
    task = await task_service.get_task(session, item.task_id, user_id)
    if task is None:
        item.task_id = None
        await session.commit()
        return 0, 0
    if task.completed_at is not None:
        return 0, 0

    removed = 0
    cards = await event_service.list_events(session, user_id, task_id=task.id)
    for card in cards:
        # The card's own completion is read only as a guard: a completed card
        # is history and is never removed, whatever its task says.
        if card.kind == EventKind.TASK and card.completed_at is None:
            await event_service.delete_event(session, card.id, user_id)
            removed += 1

    archived = 0
    if task.status != TaskStatus.ARCHIVED:
        await task_service.archive_task(session, task.id, user_id)
        archived = 1
    item.task_id = None
    await session.commit()
    return removed, archived


# ------------------------------------------------------------ keeping in step


def _slot_for(
    item: PlanItem, plan: Plan, card: Event, changed: set[str]
) -> tuple[datetime, datetime]:
    """Where an edited item's card goes: where it already is, with only the parts
    the edit changed replaced. A card dragged or rolled over on the calendar stays
    on its day when only its time or length is edited.

    A cleared time or length falls back to the plan's default, then to the card's
    own.
    """
    day = item.day if "day" in changed else card.start_at.date()
    start_time = card.start_at.time()
    if "start_time" in changed:
        start_time = item.start_time or plan.default_start_time or start_time
    minutes = int((card.end_at - card.start_at).total_seconds() // 60)
    if "duration_minutes" in changed:
        minutes = item.duration_minutes or plan.default_minutes or minutes
    start = datetime.combine(day, start_time)
    return start, start + timedelta(minutes=minutes)


async def propagate(
    session: AsyncSession, item: PlanItem, plan: Plan, changed: set[str], user_id: int
) -> None:
    """Carry an item edit to its task and card."""
    task = (
        await task_service.get_task(session, item.task_id, user_id)
        if item.task_id is not None
        else None
    )
    if not is_live(task):
        return
    card = await card_of(session, task.id, user_id)

    # Only what the edit changed: notes written on the Tasks page survive a
    # rename here. A card's title and notes are its task's, so the task is the
    # one place to write them.
    task_fields = {}
    if "title" in changed:
        task_fields["name"] = item.title
    if "detail" in changed:
        task_fields["notes"] = item.detail
    if task_fields:
        await task_service.update_task(session, task.id, TaskUpdate(**task_fields), user_id)

    if not changed & _TIME_FIELDS:
        return
    if card is None:
        # No card to follow, so the due date follows the item itself.
        _, _, end = plan_progress.effective_slot(
            plan_progress.ItemFacts(
                id=item.id, kind=item.kind, skipped=item.skipped, day=item.day,
                start_time=item.start_time, duration_minutes=item.duration_minutes,
                has_live_task=True, task_done=False,
                card_start=None, card_end=None, card_complete=False,
            ),
            plan.default_start_time,
            plan.default_minutes,
        )
        due = end.date() if end is not None else item.day
        if task.due_date != due:
            await task_service.update_task(session, task.id, TaskUpdate(due_date=due), user_id)
        return
    start, end = _slot_for(item, plan, card, changed)
    if (start, end) != (card.start_at, card.end_at):
        await ensure_routine(session, user_id, [start.date()])
        card = await event_service.update_event(
            session, card.id, EventUpdate(start_at=start, end_at=end), user_id
        )
    await sync_due_date(session, task, card, user_id)


_TIME_FIELDS = frozenset({"day", "start_time", "duration_minutes"})


async def edit_item(
    session: AsyncSession, item: PlanItem, data: ItemUpdate, user_id: int
) -> PlanItem:
    plan = await session.get(Plan, item.plan_id)
    fields = data.model_dump(exclude_unset=True)
    changed = {key for key, value in fields.items() if getattr(item, key) != value}
    check_item_update(item, plan, {key: fields[key] for key in changed})

    task = (
        await task_service.get_task(session, item.task_id, user_id)
        if item.task_id is not None
        else None
    )
    done = is_live(task) and task.completed_at is not None
    if done and changed & _TIME_FIELDS:
        raise InvalidPlan("a finished session's time is fixed")
    releasing = (fields.get("skipped") is True and "skipped" in changed) or (
        fields.get("kind") == ItemKind.REST and "kind" in changed
    )
    if done and releasing:
        raise InvalidPlan("a finished session cannot be skipped or turned into rest")

    for key in changed:
        setattr(item, key, fields[key])
    plan.updated_at = datetime.now()
    await session.commit()

    if releasing:
        await let_go(session, item, user_id)
    elif changed:
        await propagate(session, item, plan, changed, user_id)
    await session.refresh(item)
    return item


async def remove_item(session: AsyncSession, item: PlanItem, user_id: int) -> None:
    plan = await session.get(Plan, item.plan_id)
    if plan.status == PlanStatus.DONE:
        raise PlanClosed()
    await let_go(session, item, user_id)
    await session.delete(item)
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


# -------------------------------------------------------------------- shift


def _shift_iso(value: str, days: int) -> str:
    return (date.fromisoformat(value) + timedelta(days=days)).isoformat()


async def shift(session: AsyncSession, plan: Plan, days: int, from_day: date) -> int:
    """Move everything not yet done, from `from_day` on, `days` later.

    Done and skipped items stay where they are: one happened, the other was
    decided against. Cards keep their wall-clock time and length.
    """
    if plan.status == PlanStatus.DONE:
        raise PlanClosed()
    facts = await load_facts(session, plan)
    delta = timedelta(days=days)

    moving: list[tuple[PlanItem, Event | None]] = []
    for item in plan.items:
        fact = facts[item.id]
        if fact.task_done or item.skipped:
            continue
        effective_day, _, _ = plan_progress.effective_slot(
            fact, plan.default_start_time, plan.default_minutes
        )
        if effective_day < from_day:
            continue
        card = None
        if fact.card_start is not None:
            card = await card_of(session, item.task_id, plan.user_id)
        moving.append((item, card))

    await ensure_routine(
        session, plan.user_id, {(card.start_at + delta).date() for _, card in moving if card}
    )

    for item, card in moving:
        item.day = item.day + delta
        if card is not None:
            card = await event_service.update_event(
                session,
                card.id,
                EventUpdate(start_at=card.start_at + delta, end_at=card.end_at + delta),
                plan.user_id,
            )
            task = await task_service.get_task(session, item.task_id, plan.user_id)
            await sync_due_date(session, task, card, plan.user_id)

    # A phase that starts *on* the shift day contains it, like one that started
    # earlier: only its end moves. Moving its start too would push it past the
    # sessions already done in it. Phases starting after that day move whole, so
    # with only one phase ever stretched, no two can come to overlap.
    phases = []
    for phase in plan.phases:
        phase = dict(phase)
        if date.fromisoformat(phase["start_date"]) > from_day:
            phase["start_date"] = _shift_iso(phase["start_date"], days)
            phase["end_date"] = _shift_iso(phase["end_date"], days)
        elif date.fromisoformat(phase["end_date"]) >= from_day:
            phase["end_date"] = _shift_iso(phase["end_date"], days)
        phases.append(phase)
    plan.phases = phases
    if plan.start_date is not None and plan.start_date > from_day:
        plan.start_date = plan.start_date + delta
    if plan.end_date is not None and plan.end_date >= from_day:
        plan.end_date = plan.end_date + delta
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)
    return len(moving)


# ------------------------------------------------------ finish, reopen, delete


async def finish(session: AsyncSession, plan: Plan, data: FinishIn) -> None:
    """Close the plan: grade its criteria, freeze its numbers, and release every
    session that did not happen so no overdue to-dos are left behind."""
    if plan.status == PlanStatus.DONE:
        raise PlanClosed()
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

    facts = await load_facts(session, plan)
    # Frozen as of the closing day, with the health it had while it ran.
    plan.closed_on = closed_on
    frozen = plan_progress.snapshot(compute_progress(plan, facts, closed_on))
    plan.closed_on = None

    # Let go first and close last: if this stops halfway the plan is still open,
    # and finishing it again completes the job (letting go is idempotent).
    for item in plan.items:
        if item.kind == ItemKind.SESSION and not facts[item.id].task_done:
            await let_go(session, item, plan.user_id)

    plan.criteria = [
        {**c, "result": graded[c["id"]].result, "actual": graded[c["id"]].actual}
        if c["id"] in graded
        else c
        for c in plan.criteria
    ]
    plan.outcome = data.outcome
    plan.retro = data.retro
    plan.final = frozen
    plan.closed_on = closed_on
    plan.status = PlanStatus.DONE
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def reopen(session: AsyncSession, plan: Plan) -> None:
    if plan.status != PlanStatus.DONE:
        raise InvalidPlan("only a finished plan can be reopened")
    has_tasks = any(item.task_id is not None for item in plan.items)
    plan.status = PlanStatus.ACTIVE if has_tasks else PlanStatus.DRAFT
    plan.outcome = None
    plan.closed_on = None
    plan.final = None
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


async def delete_plan(session: AsyncSession, plan: Plan) -> tuple[int, int]:
    """Remove the plan. Open cards go, unfinished tasks are archived, and every
    session that happened stays exactly where it is."""
    removed = archived = 0
    for item in list(plan.items):
        cards, tasks = await let_go(session, item, plan.user_id)
        removed += cards
        archived += tasks
    await session.delete(plan)
    await session.commit()
    return removed, archived
