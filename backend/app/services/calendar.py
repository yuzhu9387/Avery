import calendar as calendar_lib
from datetime import date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Task
from app.models.event import EventSource
from app.services import events as event_service
from app.services import repeat as repeat_service
from app.services import routines as routine_service
from app.services import tasks as task_service
from app.models.task import TaskStatus
from app.services.analytics import EventSlice, split_minutes_by_day


def _is_materializable(monday: date) -> bool:
    """Only the current and next week may be created on read. History is a record."""
    today = date.today()
    this_monday = today - timedelta(days=today.isoweekday() - 1)
    return monday in (this_monday, this_monday + timedelta(days=7))


async def week_tasks(
    session: AsyncSession, monday: date, next_monday: date, user_id: int, today: date
) -> list[Task]:
    """The tasks a week view shows, placed by the frontend:

    - tasks planned in the week, except unfinished ones already overdue (those are
      shown on today, not on the past day they were planned for);
    - when the week contains today, every overdue task;
    - tasks finished in the week after their planned day (shown on the day finished).
    """
    finished = (TaskStatus.DONE, TaskStatus.ARCHIVED)
    planned = await task_service.list_tasks(
        session, user_id, planned_from=monday, planned_to=next_monday, include_archived=False
    )
    # A one-off overdue task moves to today. A repeating one's missed occurrences,
    # and a plan's missed sessions, stay on their own days (today shows one entry
    # per series or plan, placed client-side), so the week they were planned in
    # keeps them.
    chosen = {
        t.id: t for t in planned
        if t.repeat_rule_id is not None
        or t.plan_id is not None
        or not (t.status not in finished and t.planned_date < today)
    }
    if monday <= today < next_monday:
        for t in await task_service.list_tasks(session, user_id, overdue_on=today):
            chosen[t.id] = t
    done = await task_service.list_tasks(session, user_id, status=TaskStatus.DONE)
    for t in done:
        if (
            t.completed_at is not None
            and monday <= t.completed_at.date() < next_monday
            and t.planned_date is not None
            and t.completed_at.date() > t.planned_date
        ):
            chosen[t.id] = t
    return sorted(
        chosen.values(),
        key=lambda t: (t.planned_date or date.max, t.planned_time is None, t.planned_time or datetime.min.time(), t.id),
    )


async def get_week(
    session: AsyncSession,
    any_day: date,
    user_id: int,
    allow_materialize: bool = True,
    today: date | None = None,
) -> dict:
    monday, next_monday = routine_service.week_bounds(any_day)
    start = datetime.combine(monday, datetime.min.time())
    end = datetime.combine(next_monday, datetime.min.time())

    rows = await event_service.list_events(session, user_id, start=start, end=end)
    # The gate is "has the routine filled this week yet?", judged by routine events
    # that start in it. Other events (manual, synced) don't count — the routine is a
    # background layer, and gating on any event let one synced meeting skip the whole
    # week. An event bleeding in from the previous week doesn't count either: gating on
    # overlap let a single Sunday-night block leave a blank Monday.
    routine_here = [
        e for e in rows if start <= e.start_at < end and e.source == EventSource.ROUTINE
    ]
    materialized = False

    if not routine_here and allow_materialize and _is_materializable(monday):
        try:
            _, created, _ = await routine_service.materialize_week(session, monday, user_id)
        except routine_service.NoActiveRoutine:
            pass
        else:
            # `materialized` must mean "events were created", not merely "no exception
            # was raised". A routine with no blocks matching this week legitimately
            # creates nothing, and reporting true there tells the UI a lie.
            materialized = bool(created)
            if created:
                rows = await event_service.list_events(session, user_id, start=start, end=end)

    # Repeating series: always materialized HORIZON_WEEKS ahead, and a week opened
    # further out than that is filled in on read (capped, so a far jump can't write
    # years of rows).
    anchor = today or date.today()
    through = max(
        repeat_service.horizon(anchor),
        min(next_monday, anchor + timedelta(days=repeat_service.LAZY_CAP_DAYS)),
    )
    if await repeat_service.extend_user(session, user_id, through):
        rows = await event_service.list_events(session, user_id, start=start, end=end)

    return {
        "week_start": monday.isoformat(),
        "week_end": next_monday.isoformat(),
        "materialized": materialized,
        "events": rows,
        "tasks": await week_tasks(session, monday, next_monday, user_id, anchor),
    }


async def get_month(session: AsyncSession, year: int, month: int, user_id: int) -> dict:
    first = date(year, month, 1)
    days_in_month = calendar_lib.monthrange(year, month)[1]
    last_exclusive = first + timedelta(days=days_in_month)

    rows: list[Event] = await event_service.list_events(
        session,
        user_id,
        start=datetime.combine(first, datetime.min.time()),
        end=datetime.combine(last_exclusive, datetime.min.time()),
    )

    slices = [
        EventSlice(id=row.id, start_at=row.start_at, end_at=row.end_at, tag_ids=tuple(row.tag_ids))
        for row in rows
    ]
    # Timed tasks are time on the calendar too.
    month_start = datetime.combine(first, datetime.min.time())
    month_end = datetime.combine(last_exclusive, datetime.min.time())
    for task in await task_service.list_timed_tasks(session, user_id, month_start, month_end):
        start, end = task_service.task_window(task)
        slices.append(EventSlice(id=-task.id, start_at=start, end_at=end, tag_ids=tuple(task.tag_ids)))

    per_day: dict[date, dict[int, int]] = {}
    counts: dict[date, int] = {}
    totals: dict[date, int] = {}
    for slice_ in slices:
        tag_id = slice_.primary_tag_id
        for day, minutes in split_minutes_by_day(slice_).items():
            if not (first <= day < last_exclusive):
                continue
            counts[day] = counts.get(day, 0) + 1
            # Accumulate the day's total independently of the per-tag buckets.
            # Deriving it from those buckets drops every untagged event's minutes,
            # producing day cells that read "1 event, 0 minutes".
            totals[day] = totals.get(day, 0) + minutes
            if tag_id is None:
                continue
            bucket = per_day.setdefault(day, {})
            bucket[tag_id] = bucket.get(tag_id, 0) + minutes

    days = []
    for offset in range(days_in_month):
        day = first + timedelta(days=offset)
        minutes_by_tag = per_day.get(day, {})
        days.append(
            {
                "date": day.isoformat(),
                "event_count": counts.get(day, 0),
                "total_minutes": totals.get(day, 0),
                "minutes_by_primary_tag": {str(k): v for k, v in sorted(minutes_by_tag.items())},
            }
        )

    return {"year": year, "month": month, "days": days}
