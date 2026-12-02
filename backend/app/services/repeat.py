"""Repeating series of events and tasks.

Each occurrence is a real row in `events` or `tasks` carrying the rule that made it
(`repeat_rule_id`) and the date it was made for (`repeat_index_date`). A row edited
on its own is `repeat_detached`: series edits leave it alone, and because it still
holds its (rule, index_date) slot it is never generated again. Event occurrences the
user deleted are remembered in `repeat_skips`; task occurrences are archived, never
deleted, so their rows keep the slot themselves.

Rows are materialized HORIZON_WEEKS ahead of today, extended by the Sunday roll job
and lazily when a week is opened. Generation is idempotent on (rule, index_date),
backed by a unique index.

Spec: docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md
("Repeat"). Nothing here commits unless its docstring says so: the event and task
services own their transactions.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Reminder, RepeatRule, RepeatSkip, Task
from app.models.event import EventSource
from app.models.task import TaskStatus
from app.schemas.repeat import RepeatSpec
from app.services import recurrence, task_order
from app.services import reminders as reminder_service

HORIZON_WEEKS = 8
# Opening a far-future week extends its series through that week, but never past
# this many days from today: a daily rule viewed ten years out must not write ten
# years of rows.
LAZY_CAP_DAYS = 366

REPEATABLE_EVENT_SOURCES = frozenset({EventSource.MANUAL, EventSource.AGENT})

Scope = Literal["this", "following", "all"]
Kind = Literal["event", "task"]


class RepeatRejected(ValueError):
    """A repeat request that cannot be honoured; nothing was changed."""


def horizon(today: date) -> date:
    """Exclusive end of the materialized window."""
    return today + timedelta(weeks=HORIZON_WEEKS)


def _model(kind: str):
    return Event if kind == "event" else Task


# --------------------------------------------------------------------------- pattern


def _pattern(
    freq: str,
    interval: int,
    weekdays,
    month_day: int | None,
    starts_on: date,
    until: date | None,
) -> recurrence.Pattern:
    return recurrence.Pattern(
        freq=freq,
        interval=interval,
        weekdays=tuple(sorted(set(weekdays or ()))),
        month_day=month_day,
        starts_on=starts_on,
        until=until,
    )


def rule_pattern(rule: RepeatRule) -> recurrence.Pattern:
    return _pattern(
        rule.freq, rule.interval, rule.weekdays, rule.month_day, rule.starts_on, rule.until
    )


def spec_pattern(spec: RepeatSpec, starts_on: date, anchor: date | None = None) -> recurrence.Pattern:
    """The pattern a spec describes for a series starting on `starts_on`. An empty
    weekday set or month day defaults from `anchor` (the item's own date)."""
    anchor = anchor or starts_on
    weekdays = list(spec.weekdays)
    if spec.freq == "weekly" and not weekdays:
        weekdays = [anchor.isoweekday()]
    month_day = spec.month_day
    if spec.freq == "monthly" and month_day is None:
        month_day = anchor.day
    pattern = _pattern(spec.freq, spec.interval, weekdays, month_day, starts_on, spec.until)
    try:
        recurrence.validate(pattern)
    except ValueError as exc:
        raise RepeatRejected(str(exc)) from exc
    return pattern


def _first_date(pattern: recurrence.Pattern, on_or_after: date) -> date | None:
    """The first date the pattern produces on or after a day. The search window is
    wide enough for the sparsest pattern (Feb 29 every N months)."""
    span = max(400, pattern.interval * 31 * 4 + 62)
    dates = recurrence.dates_between(pattern, on_or_after, on_or_after + timedelta(days=span))
    return dates[0] if dates else None


# -------------------------------------------------------------------------- template


def event_template(event: Event) -> dict:
    return {
        "title": event.title,
        "start_time": event.start_at.time().isoformat(),
        "minutes": int((event.end_at - event.start_at).total_seconds() // 60),
        "tag_ids": list(event.tag_ids),
        "notes": event.notes,
        "task_id": event.task_id,
        "source": str(event.source),
    }


def task_template(task: Task) -> dict:
    base = task.planned_date or task.repeat_index_date
    return {
        "name": task.name,
        "planned_time": task.planned_time.isoformat() if task.planned_time else None,
        "est_minutes": task.est_minutes,
        "tag_ids": list(task.tag_ids),
        "notes": task.notes,
        "priority": str(task.priority),
        "custom_fields": dict(task.custom_fields or {}),
        # A deadline moves with each occurrence: stored as days after its planned day.
        "due_offset_days": (task.due_date - base).days
        if task.due_date is not None and base is not None
        else None,
    }


def _template(row) -> dict:
    return event_template(row) if isinstance(row, Event) else task_template(row)


def build_event(rule: RepeatRule, day: date) -> Event:
    t = rule.template
    start = datetime.combine(day, time.fromisoformat(t["start_time"]))
    return Event(
        user_id=rule.user_id,
        title=t["title"],
        start_at=start,
        end_at=start + timedelta(minutes=t["minutes"]),
        tag_ids=list(t.get("tag_ids") or []),
        notes=t.get("notes") or "",
        task_id=t.get("task_id"),
        source=t.get("source") or EventSource.MANUAL,
        repeat_rule_id=rule.id,
        repeat_index_date=day,
        repeat_detached=False,
    )


def build_task(rule: RepeatRule, day: date, sort_order: float) -> Task:
    t = rule.template
    offset = t.get("due_offset_days")
    return Task(
        user_id=rule.user_id,
        name=t["name"],
        notes=t.get("notes") or "",
        tag_ids=list(t.get("tag_ids") or []),
        priority=t.get("priority") or "normal",
        est_minutes=t.get("est_minutes"),
        custom_fields=dict(t.get("custom_fields") or {}),
        planned_date=day,
        planned_time=time.fromisoformat(t["planned_time"]) if t.get("planned_time") else None,
        due_date=day + timedelta(days=offset) if offset is not None else None,
        status=TaskStatus.TODO,
        sort_order=sort_order,
        repeat_rule_id=rule.id,
        repeat_index_date=day,
        repeat_detached=False,
    )


def _row_date(row) -> date:
    if isinstance(row, Event):
        return row.start_at.date()
    return row.planned_date


# ------------------------------------------------------------------------ generation


async def occurrences(session: AsyncSession, rule: RepeatRule) -> list:
    model = _model(rule.kind)
    stmt = (
        select(model)
        .where(model.repeat_rule_id == rule.id)
        .order_by(model.repeat_index_date, model.id)
    )
    return list((await session.scalars(stmt)).all())


async def _skipped(session: AsyncSession, rule_id: int) -> set[date]:
    rows = await session.scalars(
        select(RepeatSkip.index_date).where(RepeatSkip.repeat_rule_id == rule_id)
    )
    return set(rows.all())


async def extend_rule(session: AsyncSession, rule: RepeatRule, through: date) -> int:
    """Create every missing occurrence of `rule` with an index date before `through`
    (exclusive). Skipped dates and dates already holding a row (detached, archived,
    or moved elsewhere) are left alone. Returns how many rows were added; flushes,
    never commits."""
    model = _model(rule.kind)
    taken = set(
        (
            await session.scalars(
                select(model.repeat_index_date).where(model.repeat_rule_id == rule.id)
            )
        ).all()
    )
    taken |= await _skipped(session, rule.id)
    wanted = [
        d for d in recurrence.dates_between(rule_pattern(rule), rule.starts_on, through)
        if d not in taken
    ]
    if not wanted:
        return 0
    if rule.kind == "event":
        new_rows = [build_event(rule, day) for day in wanted]
    else:
        order = await task_order.next_sort_order(session, rule.user_id)
        new_rows = [build_task(rule, day, order + i) for i, day in enumerate(wanted)]
    session.add_all(new_rows)
    await session.flush()
    # The series' default reminders ride along on every occurrence it makes.
    for row in new_rows:
        for offset in rule.reminder_offsets or []:
            _add_offset_reminder(session, rule, row, offset, datetime.now())
    if rule.reminder_offsets:
        await session.flush()
    return len(wanted)


async def extend_user(session: AsyncSession, user_id: int, through: date) -> int:
    """Extend every series of one user through `through` (exclusive), and COMMIT.

    Two extensions can race (the roll job and an opened week, or two tabs); the
    unique (rule, index_date) index makes the loser fail rather than twin a row, and
    the loser simply reports nothing created — the winner made them."""
    rules = (
        await session.scalars(select(RepeatRule).where(RepeatRule.user_id == user_id))
    ).all()
    created = 0
    try:
        for rule in rules:
            if rule.until is not None and rule.until < rule.starts_on:
                continue
            created += await extend_rule(session, rule, through)
        if created:
            await session.commit()
    except IntegrityError:
        await session.rollback()
        return 0
    return created


async def users_with_rules(session: AsyncSession) -> list[int]:
    return list(
        (await session.scalars(select(RepeatRule.user_id).distinct().order_by(RepeatRule.user_id))).all()
    )


# ----------------------------------------------------------------------------- start


def preflight(spec: RepeatSpec, own: date | None) -> tuple[recurrence.Pattern, date]:
    """Check a new series before anything is written: its pattern, and that it
    produces a first date on or after the item's own date. Returns both."""
    if own is None:
        raise RepeatRejected("a repeating task needs a planned date (the day the series starts)")
    pattern = spec_pattern(spec, own)
    first = _first_date(pattern, own)
    if first is None:
        raise RepeatRejected("this repeat produces no dates")
    return pattern, first


async def start_series(session: AsyncSession, row, spec: RepeatSpec, today: date):
    """Make `row` (an Event or Task, not yet committed) the first occurrence of a new
    series and materialize the rest. The series starts on the row's own date; when
    the pattern does not produce that date, the row moves to the first date it does
    produce (keeping its time). Returns the row. Flushes, never commits."""
    kind: Kind = "event" if isinstance(row, Event) else "task"
    if kind == "event" and row.source not in REPEATABLE_EVENT_SOURCES:
        raise RepeatRejected("only events you made can repeat; routine and synced events can't")
    own = _row_date(row)
    pattern, first = preflight(spec, own)
    if first != own:
        _move_to(row, first)

    rule = RepeatRule(
        user_id=row.user_id,
        kind=kind,
        freq=pattern.freq,
        interval=pattern.interval,
        weekdays=list(pattern.weekdays),
        month_day=pattern.month_day,
        starts_on=first,
        until=pattern.until,
        template=_template(row),
        reminder_offsets=[],
    )
    session.add(rule)
    await session.flush()
    row.repeat_rule_id = rule.id
    row.repeat_index_date = first
    row.repeat_detached = False
    session.add(row)
    await session.flush()
    if first != own:
        # Moved onto the pattern: its offset reminders follow it (a new row has none).
        if kind == "event":
            await reminder_service.recompute_for_event(session, row)
        else:
            await reminder_service.recompute_for_task(session, row)
    await extend_rule(session, rule, max(horizon(today), first + timedelta(days=1)))
    return row


def _move_to(row, day: date) -> None:
    if isinstance(row, Event):
        delta = day - row.start_at.date()
        row.start_at = row.start_at + delta
        row.end_at = row.end_at + delta
    else:
        row.planned_date = day


# ------------------------------------------------------------------------- editing


async def get_rule(session: AsyncSession, rule_id: int | None) -> RepeatRule | None:
    if rule_id is None:
        return None
    return await session.get(RepeatRule, rule_id)


async def record_skip(session: AsyncSession, rule_id: int, day: date) -> None:
    """Remember that (rule, day) was deleted, idempotently."""
    exists = await session.scalar(
        select(RepeatSkip.id).where(
            RepeatSkip.repeat_rule_id == rule_id, RepeatSkip.index_date == day
        )
    )
    if exists is None:
        session.add(RepeatSkip(repeat_rule_id=rule_id, index_date=day))


async def split(session: AsyncSession, rule: RepeatRule, at: date) -> RepeatRule:
    """End `rule` the day before `at` and continue it as a new rule from `at`.

    Every occurrence on or after `at` moves to the new rule — detached ones too, so
    the new rule never generates a twin in a slot a detached row still holds — and
    so do the skips, so a deleted occurrence stays deleted."""
    new = RepeatRule(
        user_id=rule.user_id,
        kind=rule.kind,
        freq=rule.freq,
        interval=rule.interval,
        weekdays=list(rule.weekdays),
        month_day=rule.month_day,
        starts_on=at,
        until=rule.until,
        template=dict(rule.template),
        reminder_offsets=list(rule.reminder_offsets or []),
    )
    session.add(new)
    await session.flush()
    for row in await occurrences(session, rule):
        if row.repeat_index_date is not None and row.repeat_index_date >= at:
            row.repeat_rule_id = new.id
    skips = (
        await session.scalars(
            select(RepeatSkip).where(
                RepeatSkip.repeat_rule_id == rule.id, RepeatSkip.index_date >= at
            )
        )
    ).all()
    for skip in skips:
        skip.repeat_rule_id = new.id
    rule.until = at - timedelta(days=1)
    await session.flush()
    return new


async def _scope_targets(session: AsyncSession, row, scope: Scope) -> tuple[RepeatRule, list]:
    """The rule a series edit lands on and the rows it changes: every non-detached
    occurrence in scope, plus the edited row itself (detached or not)."""
    rule = await get_rule(session, row.repeat_rule_id)
    if scope == "following" and row.repeat_index_date <= rule.starts_on:
        scope = "all"  # nothing precedes it: "this and following" is the whole series
    if scope == "following":
        rule = await split(session, rule, row.repeat_index_date)
    rows = [r for r in await occurrences(session, rule) if not r.repeat_detached or r.id == row.id]
    return rule, rows


EVENT_COPY_FIELDS = ("title", "notes", "tag_ids", "task_id")
TASK_COPY_FIELDS = (
    "name", "notes", "tag_ids", "priority", "est_minutes", "custom_fields", "planned_time",
)


def _copy(value):
    if isinstance(value, list):
        return list(value)
    if isinstance(value, dict):
        return dict(value)
    return value


def _reject_day_change() -> None:
    raise RepeatRejected(
        "only this occurrence can move to another day; to change which days the "
        "series falls on, change its repeat"
    )


async def edit_event_series(session: AsyncSession, event: Event, fields: dict, scope: Scope) -> None:
    """Apply an edit to `event` and, by scope, to the other occurrences of its series.

    Title, notes, tags and the task link copy across. A time change re-times every
    target on its own index date (the edited row keeps exactly the times given).
    Completion is never part of an edit. Moving to another day is for one occurrence
    only. Flushes, never commits."""
    new_start = fields.get("start_at", event.start_at)
    new_end = fields.get("end_at", event.end_at)
    if new_start.date() != event.start_at.date():
        _reject_day_change()
    rule, rows = await _scope_targets(session, event, scope)
    retimed = new_start != event.start_at or new_end != event.end_at
    duration = new_end - new_start
    copy = {k: v for k, v in fields.items() if k in EVENT_COPY_FIELDS}
    for row in rows:
        for key, value in copy.items():
            setattr(row, key, _copy(value))
        if not retimed:
            continue
        if row.id == event.id:
            row.start_at, row.end_at = new_start, new_end
        else:
            start = datetime.combine(row.repeat_index_date, new_start.time())
            row.start_at, row.end_at = start, start + duration
    template = dict(rule.template)
    template.update({k: _copy(v) for k, v in copy.items()})
    if retimed:
        template["start_time"] = new_start.time().isoformat()
        template["minutes"] = int(duration.total_seconds() // 60)
    rule.template = template  # reassigned: a JSON column does not see in-place changes
    await session.flush()
    if retimed:
        # Offset reminders follow their occurrence (the single-row paths in the
        # event service do the same).
        for row in rows:
            await reminder_service.recompute_for_event(session, row)


async def edit_task_series(session: AsyncSession, task: Task, fields: dict, scope: Scope) -> None:
    """Apply an edit (never a status change) to `task` and, by scope, to the other
    occurrences of its series. Name, notes, tags, priority, size, custom fields and
    time copy across; a due date copies as "N days after the planned day". Moving to
    another day is for one occurrence only. Flushes, never commits."""
    if "planned_date" in fields and fields["planned_date"] != task.planned_date:
        _reject_day_change()
    base = task.planned_date or task.repeat_index_date
    offset = None
    if fields.get("due_date") is not None:
        offset = (fields["due_date"] - base).days
    rule, rows = await _scope_targets(session, task, scope)
    copy = {k: v for k, v in fields.items() if k in TASK_COPY_FIELDS}
    for row in rows:
        for key, value in copy.items():
            setattr(row, key, _copy(value))
        if "due_date" in fields:
            own = row.planned_date or row.repeat_index_date
            row.due_date = own + timedelta(days=offset) if offset is not None else None
    template = dict(rule.template)
    for key, value in copy.items():
        if key == "planned_time":
            template[key] = value.isoformat() if value is not None else None
        elif key == "priority":
            template[key] = str(value)
        else:
            template[key] = _copy(value)
    if "due_date" in fields:
        template["due_offset_days"] = offset
    rule.template = template
    await session.flush()
    if "planned_time" in copy:
        for row in rows:
            await reminder_service.recompute_for_task(session, row)


# ------------------------------------------------------------------ delete / archive


def _unlink(row) -> None:
    """Make a surviving occurrence a standalone item."""
    row.repeat_rule_id = None
    row.repeat_index_date = None
    row.repeat_detached = False


async def _delete_rule(session: AsyncSession, rule: RepeatRule) -> None:
    for skip in (
        await session.scalars(select(RepeatSkip).where(RepeatSkip.repeat_rule_id == rule.id))
    ).all():
        await session.delete(skip)
    await session.flush()
    await session.delete(rule)


def _effective(scope: Scope, row, rule: RepeatRule) -> Scope:
    if scope == "following" and row.repeat_index_date <= rule.starts_on:
        return "all"  # nothing precedes it
    return scope


async def delete_event_series(session: AsyncSession, event: Event, scope: Scope) -> None:
    """Delete `event` and, by scope, more of its series ("following" or "all"; "this"
    is a plain delete plus a skip, handled by the events service).

    - following: the series ends the day before; every non-detached occurrence from
      this one on is deleted, and this one whatever its state.
    - all: every non-detached occurrence (past included) and this one are deleted,
      then the rule; detached occurrences survive as standalone events.
    Flushes, never commits."""
    rule = await get_rule(session, event.repeat_rule_id)
    scope = _effective(scope, event, rule)
    rows = await occurrences(session, rule)
    if scope == "following":
        at = event.repeat_index_date
        rule.until = at - timedelta(days=1)
        for row in rows:
            if row.id == event.id or (not row.repeat_detached and row.repeat_index_date >= at):
                await session.delete(row)
        await session.flush()
        return
    for row in rows:
        if row.id == event.id or not row.repeat_detached:
            await session.delete(row)
        else:
            _unlink(row)
    await session.flush()
    await _delete_rule(session, rule)
    await session.flush()


async def archive_task_series(session: AsyncSession, task: Task, scope: Scope, today: date) -> None:
    """Archive `task` and, by scope, more of its series. Tasks are never deleted; an
    archived occurrence keeps its slot, so nothing regenerates it.

    - following: the series ends the day before; this occurrence and every
      non-detached one after it are archived.
    - all: this occurrence and every non-detached one, past included, are archived;
      the series ends today.
    Flushes, never commits."""
    rule = await get_rule(session, task.repeat_rule_id)
    scope = _effective(scope, task, rule)
    at = task.repeat_index_date
    for row in await occurrences(session, rule):
        in_scope = scope == "all" or row.repeat_index_date >= at
        if row.id == task.id or (in_scope and not row.repeat_detached):
            row.status = TaskStatus.ARCHIVED
    rule.until = at - timedelta(days=1) if scope == "following" else today
    await session.flush()


# ----------------------------------------------------------------------- rule change


async def _remove(session: AsyncSession, row) -> None:
    """Take an occurrence out of its series for good: an event is deleted; a task is
    archived (never deleted) and unlinked, so it neither shows nor holds the slot a
    later change might produce again."""
    if isinstance(row, Event):
        await session.delete(row)
    else:
        row.status = TaskStatus.ARCHIVED
        _unlink(row)


async def change_repeat(
    session: AsyncSession, row, spec: RepeatSpec | None, today: date
) -> tuple[RepeatRule | None, int | None]:
    """Start, change or stop the series `row` belongs to. Returns the rule (None when
    stopped) and the id of the occurrence to show next. Flushes, never commits.

    - Not in a series + spec: start one from this row (see `start_series`).
    - In a series + spec: a rule change applies from today on (user ruling). Past
      occurrences stay untouched on the old rule, which ends yesterday; from today,
      non-detached occurrences that no longer match are removed, the missing ones
      generated, matching ones kept exactly as they are (completion included).
      Detached occurrences always stay. Changed from a past occurrence, the item to
      show next is the nearest one on the new rule.
    - In a series + null: stop repeating from here — the series ends the day
      before, later non-detached occurrences are removed (tasks archived), and
      this row becomes a standalone item.
    """
    rule = await get_rule(session, row.repeat_rule_id)
    if rule is None:
        if spec is None:
            return None, row.id
        await start_series(session, row, spec, today)
        return await get_rule(session, row.repeat_rule_id), row.id

    if spec is None:
        at = row.repeat_index_date
        rule.until = at - timedelta(days=1)
        for other in await occurrences(session, rule):
            if other.id == row.id or other.repeat_detached or other.repeat_index_date <= at:
                continue
            if isinstance(other, Event):
                await session.delete(other)
            else:
                other.status = TaskStatus.ARCHIVED
        _unlink(row)
        await session.flush()
        if rule.until < rule.starts_on and not await occurrences(session, rule):
            await _delete_rule(session, rule)
            await session.flush()
        return None, row.id

    # User ruling: a rule change applies from today on. Occurrences before today stay
    # exactly as they are (days, completion, notes) on the old rule, which now ends
    # yesterday; the change lands on a continuation of the series starting today, so
    # nothing in the past is removed or generated.
    if rule.starts_on < today:
        rule = await split(session, rule, today)
    pattern = spec_pattern(spec, rule.starts_on, anchor=max(row.repeat_index_date, today))
    rule.freq = pattern.freq
    rule.interval = pattern.interval
    rule.weekdays = list(pattern.weekdays)
    rule.month_day = pattern.month_day
    rule.until = pattern.until
    viewed = row.repeat_index_date
    removed_self = False
    for other in await occurrences(session, rule):
        if other.repeat_detached or recurrence.matches(pattern, other.repeat_index_date):
            continue
        removed_self = removed_self or other.id == row.id
        await _remove(session, other)
    await session.flush()
    await extend_rule(session, rule, horizon(today))
    if not removed_self and row.repeat_rule_id == rule.id:
        return rule, row.id
    left = await occurrences(session, rule)
    after = [o for o in left if o.repeat_index_date >= viewed]
    nearest = after[0] if after else (left[-1] if left else None)
    return rule, nearest.id if nearest is not None else None


# ---------------------------------------------------------------------- series lists


def _when(row) -> tuple:
    if isinstance(row, Event):
        return (row.start_at, row.id)
    return (
        row.planned_date or row.repeat_index_date,
        row.planned_time is None,
        row.planned_time or time.min,
        row.id,
    )


async def series_lists(session: AsyncSession, row, today: date, limit: int = 10) -> dict:
    """The other occurrences of `row`'s series for its detail page: the next `limit`
    from today on (ascending) and the last `limit` before today (newest first).
    Archived task occurrences are left out."""
    rule = await get_rule(session, row.repeat_rule_id)
    if rule is None:
        return {"rule": None, "upcoming": [], "past": []}
    others = [
        o for o in await occurrences(session, rule)
        if o.id != row.id and not (isinstance(o, Task) and o.status == TaskStatus.ARCHIVED)
    ]
    others.sort(key=_when)

    def day(o) -> date:
        return o.start_at.date() if isinstance(o, Event) else (o.planned_date or o.repeat_index_date)

    upcoming = [o for o in others if day(o) >= today][:limit]
    past = [o for o in reversed(others) if day(o) < today][:limit]
    return {"rule": rule, "upcoming": upcoming, "past": past}


# ------------------------------------------------------------------ series reminders


def _start_of(rule: RepeatRule, row) -> datetime | None:
    return row.start_at if rule.kind == "event" else reminder_service.task_start(row)


def _add_offset_reminder(session: AsyncSession, rule: RepeatRule, row, offset: int, now: datetime) -> None:
    """An offset reminder on one occurrence, unless it would fire in the past (a
    default added to a series must not set off every occurrence already behind us)."""
    start = _start_of(rule, row)
    if start is None or start - timedelta(minutes=offset) <= now:
        return
    target = {"event_id": row.id} if rule.kind == "event" else {"task_id": row.id}
    session.add(Reminder(
        user_id=rule.user_id, remind_at=start - timedelta(minutes=offset),
        offset_minutes=offset, channel="inapp", **target,
    ))


class NotInSeries(ValueError):
    """The item is not part of a repeating series."""


async def change_series_reminder(
    session: AsyncSession, row, offset: int, add: bool, scope: Literal["following", "all"],
    now: datetime | None = None,
) -> RepeatRule:
    """Add or remove "`offset` minutes before" across a series.

    The rule remembers it (every occurrence generated later gets it). Existing
    occurrences get it too — all of them, or this one and the ones after it — except
    detached ones (edited on their own) other than `row` itself; removing drops the
    unsent reminders with that offset. Occurrences already past get nothing new.
    Flushes, never commits."""
    rule = await get_rule(session, row.repeat_rule_id)
    if rule is None:
        raise NotInSeries("this item is not part of a repeating series")
    now = now or datetime.now()
    offsets = [o for o in (rule.reminder_offsets or []) if o != offset]
    if add:
        offsets.append(offset)
    rule.reminder_offsets = sorted(offsets)  # reassigned: JSON column
    targets = [
        o for o in await occurrences(session, rule)
        if (o.id == row.id or not o.repeat_detached)
        and (scope == "all" or o.repeat_index_date >= row.repeat_index_date)
    ]
    column = Reminder.event_id if rule.kind == "event" else Reminder.task_id
    existing = {
        (r.event_id if rule.kind == "event" else r.task_id): r
        for r in (
            await session.scalars(
                select(Reminder).where(
                    column.in_([o.id for o in targets]),
                    Reminder.offset_minutes == offset,
                    Reminder.sent_at.is_(None),
                )
            )
        ).all()
    }
    for occ in targets:
        if add and occ.id not in existing:
            _add_offset_reminder(session, rule, occ, offset, now)
        elif not add and occ.id in existing:
            await session.delete(existing[occ.id])
    await session.flush()
    return rule
