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
from app.models.plan import ItemKind, PlanStatus
from app.schemas.event import EventCreate
from app.schemas.plan import ScheduleIn
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import events as event_service
from app.services import plan_progress
from app.services import routines as routine_service
from app.services import tasks as task_service
from app.services.plans import InvalidPlan, PlanClosed, is_live, load_facts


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
    todo = [
        item
        for item in plan.items
        if item.kind == ItemKind.SESSION
        and not item.skipped
        and not facts[item.id].task_done
        and facts[item.id].card_start is None
        and _in_scope(item, plan, data)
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
