from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, RoutineSkip
from app.models.event import EventSource
from app.services import calendar_links, google_calendar
from app.services import reminders as reminder_service
from app.services import repeat as repeat_service
from app.schemas.event import EventCreate, EventUpdate
from app.services import tasks as task_service
from app.services.tags import assert_tags_exist


class TaskNotFound(Exception):
    """Raised when create_event is given a task_id that does not exist."""


async def list_events(
    session: AsyncSession,
    user_id: int | None,
    *,
    start: datetime | None = None,
    end: datetime | None = None,
    task_id: int | None = None,
) -> list[Event]:
    """Returns events overlapping [start, end). Half-open so adjacent days never double-count.

    user_id stays typed as optional because callers thread it through from
    Event.user_id / Routine.user_id, but every real row now carries a real owner
    (user_id is NOT NULL at the DB level) — there is no pre-account data left to
    reach this with None.
    """
    stmt = (
        select(Event)
        .where(Event.user_id == user_id)
        .order_by(Event.start_at, Event.id)
    )
    if start is not None:
        stmt = stmt.where(Event.end_at > start)
    if end is not None:
        stmt = stmt.where(Event.start_at < end)
    if task_id is not None:
        stmt = stmt.where(Event.task_id == task_id)
    return list((await session.scalars(stmt)).all())


async def get_event(session: AsyncSession, event_id: int, user_id: int) -> Event | None:
    """Another user's event is indistinguishable from no event at all."""
    stmt = select(Event).where(Event.id == event_id, Event.user_id == user_id)
    return (await session.scalars(stmt)).first()


async def _record_skip(session: AsyncSession, user_id: int, block_id: int, day) -> None:
    """Mark (block, day) as handled by the user, idempotently: applying a routine
    change and materializing a week will not generate that occurrence again."""
    exists = await session.scalar(
        select(RoutineSkip.id).where(
            RoutineSkip.user_id == user_id,
            RoutineSkip.routine_block_id == block_id,
            RoutineSkip.day == day,
        )
    )
    if exists is None:
        session.add(RoutineSkip(user_id=user_id, routine_block_id=block_id, day=day))


async def _detach_if_routine(session: AsyncSession, event: Event) -> None:
    """A routine occurrence changed on its own keeps its source and block, but
    applying a routine change must now leave it exactly as the user left it.

    Call BEFORE changing the event's times. The first detachment records a skip for
    the day the occurrence was GENERATED on, read before anything moves: that day's
    slot now belongs to this edited occurrence, wherever it ends up. Keying on the
    current day instead made a moved occurrence regenerate at its old day and
    suppress its new day's own occurrence."""
    if event.source != EventSource.ROUTINE or event.routine_detached:
        return
    event.routine_detached = True
    if event.routine_block_id is not None:
        await _record_skip(session, event.user_id, event.routine_block_id, event.start_at.date())


async def create_event(session: AsyncSession, data: EventCreate, user_id: int) -> Event:
    """An event stands on its own. `task_id`, when given, only links the to-do this
    time was spent on (validated, never modified); `task_name` is an alias for
    `title` and mints nothing. Tasks and events are peers — see
    docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md."""
    tag_ids = list(data.tag_ids)
    if tag_ids:
        await assert_tags_exist(session, tag_ids, user_id)

    title = (data.title or data.task_name or "").strip()
    if data.task_id is not None:
        # Scoped lookup: naming another user's task must read as "not found".
        task = await task_service.get_task(session, data.task_id, user_id)
        if task is None:
            raise TaskNotFound(f"task {data.task_id} not found")
        # Snapshot defaults, not a link: changing the task later leaves these alone.
        title = title or task.name
        tag_ids = tag_ids or list(task.tag_ids)

    event = Event(
        user_id=user_id,
        task_id=data.task_id,
        title=title,
        start_at=data.start_at,
        end_at=data.end_at,
        tag_ids=tag_ids,
        source=data.source,
        routine_block_id=data.routine_block_id,
        notes=data.notes,
    )
    if data.repeat is not None:
        # The returned row is the series' first occurrence; the rest are materialized.
        await repeat_service.start_series(session, event, data.repeat, date.today())
    else:
        session.add(event)
    await session.commit()
    await session.refresh(event)
    return event


async def _push_back_if_external(
    session: AsyncSession,
    event,
    *,
    title: str,
    start_at: datetime,
    end_at: datetime,
) -> None:
    """For a mirrored external event, write the prospective values to the provider
    BEFORE the local commit. Ordering is the point: if the provider refuses, the
    local row must stay exactly as the provider last said it was — the alternative
    is Avery quietly showing times the real calendar does not have.
    """
    if event.source not in (EventSource.GOOGLE, EventSource.LARK) or not event.external_id:
        return
    if event.source == EventSource.LARK:
        # Lark write-back does not exist yet; refusing beats pretending.
        raise google_calendar.PushUnsupported(
            "this event lives on your Lark calendar — Avery can't edit it yet. "
            "Change it in Lark and it will sync back."
        )
    connection = await calendar_links.get_connection(session, event.user_id, event.source)
    if connection is None:
        raise google_calendar.PushFailed(
            "the calendar this event belongs to is no longer connected"
        )
    await google_calendar.push_update(
        session, connection, event.external_id,
        title=title, start_at=start_at, end_at=end_at,
    )


async def update_event(
    session: AsyncSession,
    event_id: int,
    data: EventUpdate,
    user_id: int,
    scope: repeat_service.Scope = "this",
) -> Event | None:
    """Validate against the PROSPECTIVE values before mutating anything.

    Assigning first and checking afterwards leaves the ORM object dirty in the
    session when the check fails: the caller gets its 422, but the next commit on
    that same session flushes the invalid row anyway. Requests share one session,
    so that is a real corruption path, not a theoretical one.

    On an occurrence of a repeating series, `scope` says how far the edit reaches:
    "this" changes only this row and detaches it from series edits; "following"
    and "all" go through `repeat.edit_event_series`. Off a series, scope is moot.
    """
    event = await get_event(session, event_id, user_id)
    if event is None:
        return None
    fields = data.model_dump(exclude_unset=True)

    new_start = fields.get("start_at", event.start_at)
    new_end = fields.get("end_at", event.end_at)
    if new_end <= new_start:
        raise ValueError("end_at must be after start_at")

    if fields.get("tag_ids"):
        await assert_tags_exist(session, fields["tag_ids"], user_id)
    if fields.get("task_id") is not None:
        # Only a link: validated (scoped to this user), never read or modified.
        if await task_service.get_task(session, fields["task_id"], user_id) is None:
            raise TaskNotFound(f"task {fields['task_id']} not found")

    # Push back only when a provider-owned field actually changed. Tags, notes and
    # completion are Avery's own; pushing on those would round-trip to Google for
    # nothing — and fail the whole edit if Google hiccups on an edit it never needed.
    new_title = fields.get("title", event.title)
    provider_fields_changed = (
        new_title != event.title or new_start != event.start_at or new_end != event.end_at
    )
    if event.repeat_rule_id is not None and scope != "this" and fields:
        # Series members are never external or routine: no push-back, no routine skip.
        await repeat_service.edit_event_series(session, event, fields, scope)
        await session.commit()
        await session.refresh(event)
        return event

    if provider_fields_changed:
        await _push_back_if_external(
            session, event, title=new_title, start_at=new_start, end_at=new_end
        )
    await _detach_if_routine(session, event)
    for key, value in fields.items():
        setattr(event, key, value)
    if event.repeat_rule_id is not None and fields:
        event.repeat_detached = True
    if "start_at" in fields:
        await reminder_service.recompute_for_event(session, event)
    await session.commit()
    await session.refresh(event)
    return event


async def move_event(
    session: AsyncSession, event_id: int, new_start: datetime, user_id: int
) -> Event | None:
    event = await get_event(session, event_id, user_id)
    if event is None:
        return None
    duration = event.end_at - event.start_at
    await _push_back_if_external(
        session, event,
        title=event.title, start_at=new_start, end_at=new_start + duration,
    )
    await _detach_if_routine(session, event)
    event.start_at = new_start
    event.end_at = new_start + duration
    if event.repeat_rule_id is not None:
        event.repeat_detached = True  # a drag on the grid moves this occurrence only
    await reminder_service.recompute_for_event(session, event)
    await session.commit()
    await session.refresh(event)
    return event


async def delete_event(
    session: AsyncSession, event_id: int, user_id: int, scope: repeat_service.Scope = "this"
) -> bool:
    """On an occurrence of a repeating series, `scope` "following" or "all" deletes
    more of the series (see `repeat.delete_event_series`); "this" deletes only this
    row and records a skip so it is not generated again."""
    event = await get_event(session, event_id, user_id)
    if event is None:
        return False
    if event.repeat_rule_id is not None and scope != "this":
        await repeat_service.delete_event_series(session, event, scope)
        await session.commit()
        return True
    if event.source in (EventSource.GOOGLE, EventSource.LARK) and event.external_id:
        if event.source == EventSource.LARK:
            raise google_calendar.PushUnsupported(
                "this event lives on your Lark calendar — Avery can't delete it yet. "
                "Delete it in Lark and the mirror will go with it."
            )
        connection = await calendar_links.get_connection(session, event.user_id, event.source)
        if connection is None:
            raise google_calendar.PushFailed(
                "the calendar this event belongs to is no longer connected"
            )
        # Remote first: a local delete that outlives a failed remote one would just
        # come back on the next sync looking like a bug.
        await google_calendar.push_delete(session, connection, event.external_id)
    if (
        event.source == EventSource.ROUTINE
        and event.routine_block_id is not None
        and not event.routine_detached
    ):
        # A deletion leaves nothing to read later, so record it now: applying a
        # routine change (and materializing the week) must not bring it back. An
        # undetached occurrence still sits on the day it was generated for. A
        # detached one recorded its original day when it was first changed, and its
        # current day may belong to another occurrence, so it records nothing new.
        await _record_skip(session, event.user_id, event.routine_block_id, event.start_at.date())
    if event.repeat_rule_id is not None and event.repeat_index_date is not None:
        # Detached or not, the row held its slot; with it gone the slot would
        # regenerate on the next extension.
        await repeat_service.record_skip(session, event.repeat_rule_id, event.repeat_index_date)
    await session.delete(event)
    await session.commit()
    return True


async def set_repeat(
    session: AsyncSession, event_id: int, user_id: int, spec, today: date | None = None
) -> dict | None:
    """Start, change or stop the event's series; see `repeat.change_repeat`. None if
    the event is not this user's."""
    event = await get_event(session, event_id, user_id)
    if event is None:
        return None
    rule, item_id = await repeat_service.change_repeat(session, event, spec, today or date.today())
    await session.commit()
    return {"rule": rule, "item_id": item_id}


async def event_series(
    session: AsyncSession, event_id: int, user_id: int, today: date | None = None
) -> dict | None:
    event = await get_event(session, event_id, user_id)
    if event is None:
        return None
    return await repeat_service.series_lists(session, event, today or date.today())


async def complete_event(session: AsyncSession, event_id: int, user_id: int) -> Event | None:
    """Idempotent: an already-complete event keeps its original timestamp. Touches
    only the event — a linked task's status is its own."""
    event = await get_event(session, event_id, user_id)
    if event is None:
        return None
    if event.completed_at is None:
        event.completed_at = datetime.now()
    await _detach_if_routine(session, event)
    await session.commit()
    await session.refresh(event)
    return event


async def uncomplete_event(session: AsyncSession, event_id: int, user_id: int) -> Event | None:
    event = await get_event(session, event_id, user_id)
    if event is None:
        return None
    event.completed_at = None
    await _detach_if_routine(session, event)
    await session.commit()
    await session.refresh(event)
    return event
