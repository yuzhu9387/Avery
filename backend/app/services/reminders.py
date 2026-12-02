"""Reminders about an event or a task.

A reminder targets exactly one event or one task. `remind_at` is always the stored
fire time; an offset reminder (`offset_minutes` set) derives it from the target's
start, and `recompute_for_event` / `recompute_for_task` keep it in step whenever an
event or task service moves the target. Delivery is in-app: the sweep marking
`sent_at` is the delivery, and a sent, undismissed reminder is a notification.

See docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md.
"""

from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Reminder, Task
from app.models.event import EventSource
from app.models.task import TaskStatus
from app.schemas.reminder import ReminderCreate, ReminderUpdate

# An untimed task has a day but no hour; its reminders count back from this.
UNTIMED_TASK_START = time(9, 0)
# Routine occurrences are regenerated when the routine changes (their reminders
# would cascade away), and synced events belong to a provider that has its own
# reminders and rewrites the rows directly. Only these sources can carry one.
REMINDABLE_SOURCES = frozenset({EventSource.MANUAL, EventSource.AGENT})


class TargetNotFound(Exception):
    """The reminder's event or task does not exist (or is another user's)."""


# Kept for callers that predate event targets.
TaskNotFound = TargetNotFound


class TargetRejected(ValueError):
    """The target exists but cannot carry this reminder."""


def task_start(task: Task) -> datetime | None:
    """Where a task's reminders count back from: its planned time, 09:00 on its
    planned day when untimed, or None when it has no planned day at all."""
    if task.planned_date is None:
        return None
    return datetime.combine(task.planned_date, task.planned_time or UNTIMED_TASK_START)


def _fire_time(start: datetime, offset_minutes: int) -> datetime:
    return start - timedelta(minutes=offset_minutes)


def _not_archived() -> Any:
    """An event reminder is always live; a task reminder is dormant while its task
    is archived. (Spelled as an OR because `task_id IN (...)` alone would drop every
    event reminder, whose task_id is NULL.)"""
    return or_(
        Reminder.event_id.is_not(None),
        Reminder.task_id.in_(select(Task.id).where(Task.status != TaskStatus.ARCHIVED)),
    )


async def list_reminders(
    session: AsyncSession,
    user_id: int,
    *,
    task_id: int | None = None,
    event_id: int | None = None,
    pending_only: bool = False,
) -> list[Reminder]:
    stmt = (
        select(Reminder)
        .where(_not_archived(), Reminder.user_id == user_id)
        .order_by(Reminder.remind_at, Reminder.id)
    )
    if task_id is not None:
        stmt = stmt.where(Reminder.task_id == task_id)
    if event_id is not None:
        stmt = stmt.where(Reminder.event_id == event_id)
    if pending_only:
        stmt = stmt.where(Reminder.sent_at.is_(None), Reminder.dismissed_at.is_(None))
    return list((await session.scalars(stmt)).all())


async def get_reminder(
    session: AsyncSession, reminder_id: int, user_id: int
) -> Reminder | None:
    stmt = select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user_id)
    return (await session.scalars(stmt)).first()


async def _target_start(
    session: AsyncSession, user_id: int, *, task_id: int | None, event_id: int | None
) -> datetime | None:
    """Validate the target (scoped to the user) and return its start."""
    if event_id is not None:
        event = (
            await session.scalars(
                select(Event).where(Event.id == event_id, Event.user_id == user_id)
            )
        ).first()
        if event is None:
            raise TargetNotFound(f"event {event_id} not found")
        if event.source not in REMINDABLE_SOURCES:
            raise TargetRejected(
                f"a {event.source} event can't carry reminders: "
                + (
                    "it is regenerated from your routine"
                    if event.source == EventSource.ROUTINE
                    else "its own calendar owns its reminders"
                )
            )
        return event.start_at
    task = (
        await session.scalars(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    ).first()
    if task is None:
        raise TargetNotFound(f"task {task_id} not found")
    return task_start(task)


def _offset_fire_time(start: datetime | None, offset_minutes: int) -> datetime:
    if start is None:
        raise TargetRejected(
            "this to-do has no planned date to count back from — give it one, "
            "or set the reminder for a specific time"
        )
    return _fire_time(start, offset_minutes)


async def create_reminder(
    session: AsyncSession, data: ReminderCreate, user_id: int
) -> Reminder:
    start = await _target_start(session, user_id, task_id=data.task_id, event_id=data.event_id)
    remind_at = (
        data.remind_at
        if data.offset_minutes is None
        else _offset_fire_time(start, data.offset_minutes)
    )
    reminder = Reminder(
        user_id=user_id,
        task_id=data.task_id,
        event_id=data.event_id,
        remind_at=remind_at,
        offset_minutes=data.offset_minutes,
        channel=data.channel,
    )
    session.add(reminder)
    await session.commit()
    await session.refresh(reminder)
    return reminder


async def update_reminder(
    session: AsyncSession, reminder_id: int, data: ReminderUpdate, user_id: int
) -> Reminder | None:
    reminder = await get_reminder(session, reminder_id, user_id)
    if reminder is None:
        return None
    fields = data.model_dump(exclude_unset=True)
    read = fields.pop("read", None)

    # Work out the new fire time before assigning anything, so a rejected change
    # leaves the row clean for the next commit on this session.
    new_remind_at = reminder.remind_at
    if "offset_minutes" in fields:
        start = await _target_start(
            session, user_id, task_id=reminder.task_id, event_id=reminder.event_id
        )
        new_remind_at = _offset_fire_time(start, fields["offset_minutes"])
    elif "remind_at" in fields:
        new_remind_at = fields["remind_at"]
        fields["offset_minutes"] = None  # a specific time is an absolute reminder
    fields["remind_at"] = new_remind_at

    if new_remind_at != reminder.remind_at and reminder.sent_at is not None:
        # Moving a reminder that already fired re-arms it: it will fire (and show
        # as unread) again at its new time.
        reminder.sent_at = None
        reminder.read_at = None
    for key, value in fields.items():
        setattr(reminder, key, value)
    if read is True and reminder.read_at is None:
        reminder.read_at = datetime.now()
    elif read is False:
        reminder.read_at = None
    await session.commit()
    await session.refresh(reminder)
    return reminder


async def delete_reminder(session: AsyncSession, reminder_id: int, user_id: int) -> bool:
    reminder = await get_reminder(session, reminder_id, user_id)
    if reminder is None:
        return False
    await session.delete(reminder)
    await session.commit()
    return True


async def _recompute(session: AsyncSession, target_column, target_id: int, start: datetime | None) -> None:
    if start is None:
        # No start to follow (a task taken off the calendar): leave the last fire
        # time alone rather than invent one. Re-planning brings it back in step.
        return
    pending = (
        await session.scalars(
            select(Reminder).where(
                target_column == target_id,
                Reminder.offset_minutes.is_not(None),
                Reminder.sent_at.is_(None),
            )
        )
    ).all()
    for reminder in pending:
        reminder.remind_at = _fire_time(start, reminder.offset_minutes)


async def recompute_for_event(session: AsyncSession, event: Event) -> None:
    """Move the event's unsent offset reminders to follow its start. Does not
    commit: the caller's commit saves the move and the reminders together."""
    await _recompute(session, Reminder.event_id, event.id, event.start_at)


async def recompute_for_task(session: AsyncSession, task: Task) -> None:
    """As recompute_for_event, for a task's planned date and time."""
    await _recompute(session, Reminder.task_id, task.id, task_start(task))


async def list_due(session: AsyncSession, now: datetime) -> list[Reminder]:
    stmt = (
        select(Reminder)
        .where(
            _not_archived(),
            Reminder.remind_at <= now,
            Reminder.sent_at.is_(None),
            Reminder.dismissed_at.is_(None),
        )
        .order_by(Reminder.remind_at, Reminder.id)
    )
    return list((await session.scalars(stmt)).all())


def _delivered(user_id: int) -> Any:
    """A notification: this user's reminder, sent, not dismissed, target live."""
    return (
        Reminder.user_id == user_id,
        Reminder.sent_at.is_not(None),
        Reminder.dismissed_at.is_(None),
        _not_archived(),
    )


def _target_summary(reminder: Reminder, events: dict[int, Event], tasks: dict[int, Task]) -> dict | None:
    if reminder.event_id is not None:
        event = events.get(reminder.event_id)
        if event is None:
            return None
        return {
            "kind": "event", "id": event.id, "title": event.title, "start_at": event.start_at,
            "timed": not event.all_day, "done": event.completed_at is not None,
        }
    task = tasks.get(reminder.task_id)
    if task is None:
        return None
    return {
        "kind": "task", "id": task.id, "title": task.name, "start_at": task_start(task),
        "timed": task.planned_time is not None, "done": task.status == TaskStatus.DONE,
    }


async def list_notifications(session: AsyncSession, user_id: int, limit: int = 50) -> list[dict]:
    """Delivered reminders, newest delivery first, each with its target's summary."""
    reminders = (
        await session.scalars(
            select(Reminder)
            .where(*_delivered(user_id))
            .order_by(Reminder.sent_at.desc(), Reminder.remind_at.desc(), Reminder.id.desc())
            .limit(limit)
        )
    ).all()
    event_ids = {r.event_id for r in reminders if r.event_id is not None}
    task_ids = {r.task_id for r in reminders if r.task_id is not None}
    events = (
        {e.id: e for e in await session.scalars(select(Event).where(Event.id.in_(event_ids)))}
        if event_ids else {}
    )
    tasks = (
        {t.id: t for t in await session.scalars(select(Task).where(Task.id.in_(task_ids)))}
        if task_ids else {}
    )
    out = []
    for reminder in reminders:
        target = _target_summary(reminder, events, tasks)
        if target is None:  # cascade makes this impossible; never 500 the bell on it
            continue
        out.append({
            "id": reminder.id, "remind_at": reminder.remind_at, "sent_at": reminder.sent_at,
            "read_at": reminder.read_at, "offset_minutes": reminder.offset_minutes,
            "target": target,
        })
    return out


async def mark_all_read(session: AsyncSession, user_id: int, now: datetime) -> int:
    """Mark every unread notification read. Returns how many changed."""
    result = await session.execute(
        update(Reminder)
        .where(*_delivered(user_id), Reminder.read_at.is_(None))
        .values(read_at=now)
        .execution_options(synchronize_session="fetch")
    )
    await session.commit()
    return result.rowcount


async def mark_sent(session: AsyncSession, reminder_id: int, when: datetime) -> Reminder | None:
    """Mark one reminder sent — only if nothing else has. Returns None when it was
    already sent, so two overlapping sweeps (a Cloud Scheduler retry) can never
    both deliver it."""
    result = await session.execute(
        update(Reminder)
        .where(Reminder.id == reminder_id, Reminder.sent_at.is_(None))
        .values(sent_at=when)
        .execution_options(synchronize_session="fetch")
    )
    await session.commit()
    if result.rowcount != 1:
        return None
    reminder = await session.get(Reminder, reminder_id)
    if reminder is not None:
        await session.refresh(reminder)
    return reminder
