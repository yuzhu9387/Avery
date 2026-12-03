from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Task
from app.models.task import TaskStatus
from app.schemas.task import TaskCreate, TaskMove, TaskRePlan, TaskUpdate
from app.services import analytics
from app.services import reminders as reminder_service
from app.services import events as event_service
from app.services import tags as tag_service
from app.services import task_order
from app.services import task_values
from app.services import routines as routine_service
from app.services import repeat as repeat_service


DEFAULT_TASK_MINUTES = 30


class RePlanRejected(ValueError):
    """A re-plan request naming something it may not move; nothing was moved."""


class TaskRejected(ValueError):
    """A task change that would leave the row invalid (e.g. a time without a day)."""


def task_window(task: Task) -> tuple[datetime, datetime] | None:
    """The slot a timed task occupies on the calendar, or None for an untimed one.

    A task only has a time when it has both a planned day and a start time; it then
    runs est_minutes, or DEFAULT_TASK_MINUTES when that is unset.
    """
    if task.planned_date is None or task.planned_time is None:
        return None
    start = datetime.combine(task.planned_date, task.planned_time)
    return start, start + timedelta(minutes=task.est_minutes or DEFAULT_TASK_MINUTES)


# A timed task longer than this is not something anyone plans; bounding the lookback
# keeps the window query on the planned_date index.
_MAX_TASK_SPAN = timedelta(days=7)


async def list_timed_tasks(
    session: AsyncSession, user_id: int, start: datetime, end: datetime
) -> list[Task]:
    """Timed tasks whose slot overlaps [start, end), done or not. Archived tasks are
    left out: archive is how a to-do that turned out not to matter is removed, and its
    slot is drawn nowhere, so counting it would inflate totals nobody can trace.
    Time logged against it through linked events still counts."""
    stmt = (
        select(Task)
        .where(
            Task.user_id == user_id,
            Task.status != TaskStatus.ARCHIVED,
            Task.planned_time.is_not(None),
            Task.planned_date >= (start - _MAX_TASK_SPAN).date(),
            Task.planned_date <= end.date(),
        )
        .order_by(Task.planned_date, Task.planned_time, Task.id)
    )
    rows = (await session.scalars(stmt)).all()
    return [t for t in rows if (w := task_window(t)) is not None and w[1] > start and w[0] < end]


async def list_tasks(
    session: AsyncSession,
    user_id: int,
    *,
    status: TaskStatus | None = None,
    include_archived: bool = False,
    planned_from: date | None = None,
    planned_to: date | None = None,
    unscheduled: bool = False,
    overdue_on: date | None = None,
    collapse_series: bool = False,
) -> list[Task]:
    stmt = (
        select(Task)
        .where(Task.user_id == user_id)
        .order_by(Task.sort_order, Task.id)
    )
    if status is not None:
        stmt = stmt.where(Task.status == status)
    if planned_from is not None:
        stmt = stmt.where(Task.planned_date >= planned_from)
    if planned_to is not None:
        stmt = stmt.where(Task.planned_date < planned_to)
    if unscheduled:
        stmt = stmt.where(Task.planned_date.is_(None))
    if overdue_on is not None:
        # The one meaning of "overdue": planned before that day and not finished.
        stmt = stmt.where(
            Task.planned_date < overdue_on,
            Task.status.not_in([TaskStatus.DONE, TaskStatus.ARCHIVED]),
        )
    if not include_archived and status != TaskStatus.ARCHIVED:
        stmt = stmt.where(Task.status != TaskStatus.ARCHIVED)
    rows = list((await session.scalars(stmt)).all())
    return collapse_to_series(rows) if collapse_series else rows


def collapse_to_series(rows: list[Task]) -> list[Task]:
    """One row per repeating series, for lists where a series is one thing to do: its
    earliest open occurrence (the oldest missed one first, so a miss stays visible;
    ticking it brings up the next), or — when none is open — its latest finished
    one. Non-repeating tasks pass through; order is otherwise kept."""
    open_statuses = (TaskStatus.TODO, TaskStatus.DOING)
    chosen: dict[int, Task] = {}
    for t in rows:
        if t.repeat_rule_id is None:
            continue
        cur = chosen.get(t.repeat_rule_id)
        key = lambda x: (x.planned_date or date.max, x.id)  # noqa: E731
        if cur is None:
            chosen[t.repeat_rule_id] = t
        elif t.status in open_statuses and (cur.status not in open_statuses or key(t) < key(cur)):
            chosen[t.repeat_rule_id] = t
        elif cur.status not in open_statuses and t.status not in open_statuses and key(t) > key(cur):
            chosen[t.repeat_rule_id] = t
    keep = {id(t) for t in chosen.values()}
    return [t for t in rows if t.repeat_rule_id is None or id(t) in keep]


async def get_task(session: AsyncSession, task_id: int, user_id: int) -> Task | None:
    """Another user's task is indistinguishable from no task at all."""
    stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
    return (await session.scalars(stmt)).first()


async def task_stats(
    session: AsyncSession, task_id: int, user_id: int, today: date | None = None
) -> dict | None:
    """Time spent on the task: its own planned slots that have started by the end
    of `today` — every occurrence's, for a repeating task. (Events carry no link to
    tasks, so they never count here.)

    `today` is injectable so the result is testable without patching the clock; it
    defaults to the real current date.
    """
    task = await get_task(session, task_id, user_id)
    if task is None:
        return None

    anchor = today or date.today()
    week_start, week_end = routine_service.week_bounds(anchor)
    month_start = anchor.replace(day=1)
    month_end = date(
        anchor.year + (anchor.month == 12), (anchor.month % 12) + 1, 1
    )
    if task.repeat_rule_id is not None:
        members = list((await session.scalars(
            select(Task).where(
                Task.repeat_rule_id == task.repeat_rule_id,
                Task.user_id == user_id,
                Task.status != TaskStatus.ARCHIVED,
            )
        )).all())
    else:
        members = [task]
    cutoff = datetime.combine(anchor + timedelta(days=1), datetime.min.time())
    slices = []
    for member in members:
        window = task_window(member)
        if window is not None and window[0] < cutoff:
            slices.append(analytics.EventSlice(-member.id, window[0], window[1], tuple(member.tag_ids)))

    def minutes_within(lo: date, hi: date) -> int:
        return sum(
            analytics.minutes_in_window(
                s,
                datetime.combine(lo, datetime.min.time()),
                datetime.combine(hi, datetime.min.time()),
            )
            for s in slices
        )


    return {
        "task_id": task_id,
        "minutes_this_week": minutes_within(week_start, week_end),
        "minutes_this_month": minutes_within(month_start, month_end),
        "minutes_all_time": sum(
            int((s.end_at - s.start_at).total_seconds() // 60) for s in slices
        ),
    }


class NeighbourNotFound(Exception):
    """A move/create named a neighbour task that is missing or belongs to someone else."""

    def __init__(self, task_id: int):
        super().__init__(f"task {task_id} not found")
        self.task_id = task_id


async def _neighbour(session: AsyncSession, task_id: int | None, user_id: int) -> Task | None:
    if task_id is None:
        return None
    found = await get_task(session, task_id, user_id)
    if found is None:
        raise NeighbourNotFound(task_id)
    return found


async def create_task(session: AsyncSession, data: TaskCreate, user_id: int) -> Task:
    if data.repeat is not None:
        # Before anything is added: a rejected repeat must leave the session clean.
        repeat_service.preflight(data.repeat, data.planned_date)
    await tag_service.assert_tags_exist(session, data.tag_ids, user_id)
    payload = data.model_dump(exclude={"after_id", "custom_fields", "repeat"})
    payload["custom_fields"] = await task_values.merge_custom_fields(
        session, user_id, {}, data.custom_fields
    )
    after = await _neighbour(session, data.after_id, user_id)
    task = Task(user_id=user_id, **payload)
    task.sort_order = await task_order.next_sort_order(session, user_id)
    if task.status == TaskStatus.DONE:
        task.completed_at = datetime.now()
    session.add(task)
    if after is not None:
        await session.flush()
        await task_order.place(session, user_id, task, after=after, before=None)
    if data.repeat is not None:
        # The returned row is the series' first occurrence; the rest are materialized.
        await repeat_service.start_series(session, task, data.repeat, date.today())
    await session.commit()
    await session.refresh(task)
    return task


async def update_task(
    session: AsyncSession,
    task_id: int,
    data: TaskUpdate,
    user_id: int,
    scope: repeat_service.Scope = "this",
) -> Task | None:
    """On an occurrence of a repeating series, `scope` says how far an edit reaches:
    "this" changes only this row and detaches it from series edits; "following" and
    "all" go through `repeat.edit_task_series`. A status change is always this
    occurrence's own — it never detaches and never copies."""
    task = await get_task(session, task_id, user_id)
    if task is None:
        return None
    fields = data.model_dump(exclude_unset=True)
    if (
        task.plan_id is not None
        and "planned_date" in fields
        and "due_date" not in fields
        and fields["planned_date"] != task.planned_date
    ):
        # A plan task's day is both its When and its Due: moving it (dragging it on
        # the calendar, say) moves the due date too, so it never reads as overdue
        # on a day it has left.
        fields["due_date"] = fields["planned_date"]
    # Checked against the prospective row, before anything is assigned: a rejected
    # change must not leave the ORM object dirty for the next commit to flush.
    new_date = fields.get("planned_date", task.planned_date)
    new_time = fields.get("planned_time", task.planned_time)
    if new_time is not None and new_date is None:
        raise TaskRejected("planned_time needs a planned_date")
    if "tag_ids" in fields:
        await tag_service.assert_tags_exist(session, fields["tag_ids"], user_id)
    if "custom_fields" in fields:
        # Reassign a new dict: a plain JSON column does not see in-place mutation.
        fields["custom_fields"] = await task_values.merge_custom_fields(
            session, user_id, task.custom_fields, fields["custom_fields"]
        )
    edits = {k: v for k, v in fields.items() if k != "status"}
    if task.repeat_rule_id is not None and scope != "this" and edits:
        await repeat_service.edit_task_series(session, task, edits, scope)
    else:
        for key, value in edits.items():
            setattr(task, key, value)
        if task.repeat_rule_id is not None and edits:
            task.repeat_detached = True
    if "status" in fields:
        task.status = fields["status"]
        if fields["status"] == TaskStatus.DONE:
            task.completed_at = datetime.now()
        elif fields["status"] != TaskStatus.ARCHIVED:
            task.completed_at = None
        # Archiving keeps the finish stamp, exactly as archive_task (DELETE) does, so
        # a task finished and then archived still records when it was finished.
    if "planned_date" in fields or "planned_time" in fields:
        await reminder_service.recompute_for_task(session, task)
    await session.commit()
    await session.refresh(task)
    return task


async def re_plan_tasks(session: AsyncSession, data: TaskRePlan, user_id: int) -> list[Task]:
    """Move unfinished to-dos onto another day, keeping each one's planned time.

    All-or-nothing: every id is checked before anything moves, so one bad id leaves
    every task as it was. Another user's task counts as unknown.
    """
    stmt = (
        select(Task)
        .where(Task.id.in_(data.task_ids), Task.user_id == user_id)
        .order_by(Task.id)
    )
    tasks = list((await session.scalars(stmt)).all())
    found = {t.id for t in tasks}
    missing = [i for i in data.task_ids if i not in found]
    if missing:
        raise RePlanRejected(f"unknown task ids: {missing}")
    finished = [t.id for t in tasks if t.status in (TaskStatus.DONE, TaskStatus.ARCHIVED)]
    if finished:
        raise RePlanRejected(f"already finished: {finished}")
    for task in tasks:
        if task.repeat_rule_id is not None and task.planned_date != data.to_date:
            task.repeat_detached = True  # moved on its own, like any one-off edit
        if task.plan_id is not None:
            task.due_date = data.to_date  # a plan task's due date follows its day
        task.planned_date = data.to_date
        await reminder_service.recompute_for_task(session, task)
    await session.commit()
    for task in tasks:
        await session.refresh(task)
    return tasks


async def move_task(
    session: AsyncSession, task_id: int, data: TaskMove, user_id: int
) -> Task | None:
    task = await get_task(session, task_id, user_id)
    if task is None:
        return None
    after = await _neighbour(session, data.after_id, user_id)
    before = await _neighbour(session, data.before_id, user_id)
    await task_order.place(session, user_id, task, after=after, before=before)
    await session.commit()
    await session.refresh(task)
    return task


async def archive_task(
    session: AsyncSession,
    task_id: int,
    user_id: int,
    scope: repeat_service.Scope = "this",
    today: date | None = None,
) -> Task | None:
    """Tasks are never hard-deleted. Events freeze onto a task and carry the minutes
    every ratio is computed from, so removing the row would silently rewrite history —
    the same reason tags archive rather than delete. Idempotent.

    On an occurrence of a repeating series, `scope` "following" or "all" archives
    more of the series (see `repeat.archive_task_series`).
    """
    task = await get_task(session, task_id, user_id)
    if task is None:
        return None
    if task.repeat_rule_id is not None and scope != "this":
        await repeat_service.archive_task_series(session, task, scope, today or date.today())
    task.status = TaskStatus.ARCHIVED
    await session.commit()
    await session.refresh(task)
    return task


async def set_repeat(
    session: AsyncSession, task_id: int, user_id: int, spec, today: date | None = None
) -> dict | None:
    """Start, change or stop the task's series; see `repeat.change_repeat`. None if
    the task is not this user's."""
    task = await get_task(session, task_id, user_id)
    if task is None:
        return None
    rule, item_id = await repeat_service.change_repeat(session, task, spec, today or date.today())
    await session.commit()
    return {"rule": rule, "item_id": item_id}


async def task_series(
    session: AsyncSession, task_id: int, user_id: int, today: date | None = None
) -> dict | None:
    task = await get_task(session, task_id, user_id)
    if task is None:
        return None
    return await repeat_service.series_lists(session, task, today or date.today())


async def create_by_name(
    session: AsyncSession,
    name: str,
    tag_ids: list[int],
    user_id: int | None,
    due_date: date | None = None,
) -> Task:
    """Always mints a new Task. Used where reuse would be wrong — see create_event."""
    task = Task(
        user_id=user_id,
        name=name,
        tag_ids=list(tag_ids),
        due_date=due_date,
        sort_order=await task_order.next_sort_order(session, user_id)
        if user_id is not None
        else 0.0,
    )
    session.add(task)
    await session.commit()
    await session.refresh(task)
    return task


async def find_or_create_by_name(
    session: AsyncSession, name: str, tag_ids: list[int], user_id: int | None
) -> Task:
    """Used by event creation and routine materialization to keep one Task per name
    *per user* — two accounts naming a task "Work" must never share a row.

    Archived tasks are skipped deliberately: matching them would let the Sunday roll
    re-attach a fresh week of events to a task the user archived, undoing the archive
    every week and showing events whose task appears in no picker.
    """
    stmt = (
        select(Task)
        .where(
            Task.name == name,
            Task.status != TaskStatus.ARCHIVED,
            Task.user_id == user_id,
        )
        .order_by(Task.id)
    )
    existing = (await session.scalars(stmt)).first()
    if existing is not None:
        return existing
    return await create_by_name(session, name, tag_ids, user_id)
