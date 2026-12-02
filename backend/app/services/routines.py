from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Routine, RoutineBlock, RoutineSkip, Task
from app.models.event import EventSource
from app.models.task import TaskStatus
from app.schemas.routine import (
    ApplyScope,
    AppliedRange,
    RoutineBlockCreate,
    RoutineBlocksReplace,
    RoutineBlockUpdate,
    RoutineCreate,
    RoutineUpdate,
)
from app.services import events as event_service
from app.services import tags as tag_service


class NoActiveRoutine(Exception):
    """Raised when materialization is requested but no active routine exists."""


class ActiveRoutineError(Exception):
    """Raised when deleting the currently active routine version is attempted.

    Deleting it would leave nothing generating future weeks with no warning —
    the same silent-empty-week failure `_deactivate_others` exists to prevent
    on the create/activate side. The fix is the same: activate another version
    first, then delete this one.
    """


def week_bounds(any_day: date) -> tuple[date, date]:
    """Monday and the following Monday for the week containing `any_day`."""
    monday = any_day - timedelta(days=any_day.isoweekday() - 1)
    return monday, monday + timedelta(days=7)


async def list_routines(session: AsyncSession, user_id: int) -> list[Routine]:
    """Every version, most recently changed first — the order the version list shows.

    `id desc` breaks ties: two versions created in the same clock tick (which the
    tests do, and a fast double-click can) would otherwise come back in an
    arbitrary order and the list would appear to shuffle between loads.
    """
    stmt = (
        select(Routine)
        .where(Routine.user_id == user_id)
        .order_by(Routine.updated_at.desc(), Routine.id.desc())
    )
    return list((await session.scalars(stmt)).all())


async def _deactivate_others(
    session: AsyncSession, keep_id: int | None, user_id: int | None
) -> None:
    """Enforce at most one active routine *per user*.

    Nothing in the schema enforces this, and before it was enforced here the
    consequence was silent: `create_routine` defaulted `is_active=True` without
    clearing anyone else, and `get_active_routine` then picked the highest id
    among the actives. Creating a second routine therefore shadowed the first,
    so week materialization read an empty routine and generated nothing —
    with no error anywhere.
    """
    stmt = select(Routine).where(Routine.is_active.is_(True), Routine.user_id == user_id)
    for other in (await session.scalars(stmt)).all():
        if other.id != keep_id:
            other.is_active = False


async def touch_routine(session: AsyncSession, routine_id: int) -> None:
    """Move a routine's `updated_at` because one of its blocks changed.

    A block lives in its own table, so adding or editing one does not touch the
    routine row and `onupdate` never fires. Without this the version list would
    order by when a routine was last *renamed*, which is not what changed.
    """
    routine = await session.get(Routine, routine_id)
    if routine is not None:
        routine.updated_at = datetime.now()


async def get_routine(
    session: AsyncSession, routine_id: int, user_id: int
) -> Routine | None:
    # populate_existing re-runs the selectin load of `blocks`. Without it, a Routine
    # already in the identity map returns a stale block list after an add or delete.
    stmt = (
        select(Routine)
        .where(Routine.id == routine_id, Routine.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return (await session.scalars(stmt)).first()


async def get_active_routine(session: AsyncSession, user_id: int | None) -> Routine | None:
    stmt = (
        select(Routine)
        .where(Routine.is_active.is_(True), Routine.user_id == user_id)
        .order_by(Routine.id.desc())
        .execution_options(populate_existing=True)
    )
    return (await session.scalars(stmt)).first()


async def create_routine(
    session: AsyncSession, data: RoutineCreate, user_id: int
) -> Routine:
    fields = data.model_dump()
    copy_blocks = fields.pop("copy_blocks_from_active")

    source_blocks: list[RoutineBlock] = []
    if copy_blocks:
        # Read the source before adding the new routine: creating an active one
        # deactivates the old active, which is exactly the routine we want to copy.
        active = await get_active_routine(session, user_id)
        if active is not None:
            source_blocks = list(active.blocks)

    routine = Routine(user_id=user_id, **fields)
    session.add(routine)
    await session.flush()  # assigns routine.id, needed for the copied blocks

    for block in source_blocks:
        session.add(
            RoutineBlock(
                routine_id=routine.id,
                days=list(block.days),
                start_time=block.start_time,
                end_time=block.end_time,
                task_name=block.task_name,
                tag_ids=list(block.tag_ids),
                sort_order=block.sort_order,
            )
        )

    if routine.is_active:
        await _deactivate_others(session, keep_id=routine.id, user_id=user_id)

    await session.commit()
    return await get_routine(session, routine.id, user_id)


async def update_routine(
    session: AsyncSession, routine_id: int, data: RoutineUpdate, user_id: int
) -> Routine | None:
    routine = await get_routine(session, routine_id, user_id)
    if routine is None:
        return None
    fields = data.model_dump(exclude_unset=True)
    for key, value in fields.items():
        setattr(routine, key, value)

    # Only a change to the version's own content moves `updated_at`. Activating or
    # retiring a version is not an edit to it -- treating it as one would make every
    # switch rewrite both rows' timestamps and destroy the ordering the list depends on.
    if any(key in fields for key in ("name", "note")):
        routine.updated_at = datetime.now()

    # Activating this version is what retires whichever one was active before;
    # that is the whole mechanism for switching back to an older version.
    if routine.is_active:
        await _deactivate_others(session, keep_id=routine.id, user_id=user_id)
    await session.commit()
    return await get_routine(session, routine_id, user_id)


async def delete_routine(session: AsyncSession, routine_id: int, user_id: int) -> bool:
    routine = await get_routine(session, routine_id, user_id)
    if routine is None:
        return False
    if routine.is_active:
        raise ActiveRoutineError(routine_id)
    await session.delete(routine)
    await session.commit()
    return True


async def get_block(
    session: AsyncSession, block_id: int, user_id: int
) -> RoutineBlock | None:
    """Blocks carry no user_id of their own — ownership flows through the routine."""
    stmt = (
        select(RoutineBlock)
        .join(Routine, RoutineBlock.routine_id == Routine.id)
        .where(RoutineBlock.id == block_id, Routine.user_id == user_id)
    )
    return (await session.scalars(stmt)).first()


async def create_block(
    session: AsyncSession, routine_id: int, data: RoutineBlockCreate, user_id: int
) -> RoutineBlock | None:
    if await get_routine(session, routine_id, user_id) is None:
        return None
    await tag_service.assert_tags_exist(session, data.tag_ids, user_id)
    block = RoutineBlock(routine_id=routine_id, **data.model_dump())
    session.add(block)
    await touch_routine(session, routine_id)
    await session.commit()
    await session.refresh(block)
    return block


async def update_block(
    session: AsyncSession, block_id: int, data: RoutineBlockUpdate, user_id: int
) -> RoutineBlock | None:
    block = await get_block(session, block_id, user_id)
    if block is None:
        return None
    fields = data.model_dump(exclude_unset=True)
    if "tag_ids" in fields:
        await tag_service.assert_tags_exist(session, fields["tag_ids"], user_id)
    for key, value in fields.items():
        setattr(block, key, value)
    await touch_routine(session, block.routine_id)
    await session.commit()
    await session.refresh(block)
    return block


async def delete_block(session: AsyncSession, block_id: int, user_id: int) -> bool:
    block = await get_block(session, block_id, user_id)
    if block is None:
        return False
    # Read the parent id before the delete: afterwards `block` is detached and
    # touching its attributes would raise rather than return the id.
    routine_id = block.routine_id
    await session.delete(block)
    await touch_routine(session, routine_id)
    await session.commit()
    return True


async def _days_with_routine_events(
    session: AsyncSession, monday: date, next_monday: date, user_id: int | None
) -> set[date]:
    """Days the routine has already filled — the idempotency guard for
    materialization.

    Only routine events count (detached ones included: they were generated, then
    edited). The routine is a background layer, so a dentist appointment or a
    synced Google/Lark event on a day must not stop that day's routine; judging by
    *any* event did exactly that, and one synced event blanked the whole day.

    Occupancy is judged by where an event *starts*, not by every day it touches.
    Judging by touch looked safer and was catastrophic: the seeded rest block runs
    23:00->07:00 nightly, so Sunday's rest always bled into Monday, marked it occupied,
    and silently dropped Monday's eight blocks from every week after the first.

    The cost of this choice is that a long manual event spilling past midnight can now
    have routine blocks materialized over it, producing an overlap. Overlaps are a
    condition this system already detects (`Evaluation.overlaps`) and the Review page
    warns about, so they are visible and fixable. Silent loss is neither. This also makes
    the rule agree with `get_week`'s gate instead of contradicting it.
    """
    rows = await event_service.list_events(
        session,
        user_id,
        start=datetime.combine(monday, datetime.min.time()),
        end=datetime.combine(next_monday, datetime.min.time()),
    )
    return {
        e.start_at.date()
        for e in rows
        if e.source == EventSource.ROUTINE and monday <= e.start_at.date() < next_monday
    }


async def _resolve_inherited_tags(
    session: AsyncSession, task_name: str, cache: dict[str, list[int]], user_id: int | None
) -> list[int]:
    """Tags a block with no tags of its own inherits from a same-named Task.

    Read-only — never creates a Task. Materialization stopped minting Tasks for
    routine blocks, but a task of that name may still exist (created by hand, or
    a leftover from before this change), and its tags are still the fallback a
    block with none of its own should pick up. Archived tasks are skipped: an
    archived task's tags must not leak into newly materialized events. Scoped to
    the routine's owner: another user's same-named task donates nothing.
    """
    if task_name not in cache:
        existing = (
            await session.scalars(
                select(Task)
                .where(
                    Task.name == task_name,
                    Task.status != TaskStatus.ARCHIVED,
                    Task.user_id == user_id,
                )
                .order_by(Task.id)
            )
        ).first()
        cache[task_name] = list(existing.tag_ids) if existing else []
    return list(cache[task_name])


async def preview_week(
    session: AsyncSession, any_day: date, user_id: int | None, routine: Routine | None = None
) -> tuple[date, list[dict]] | None:
    """What materialize_week WOULD create, without writing anything.

    Deliberately shares the day/block selection and the midnight-wrap arithmetic with
    materialize_week rather than reimplementing it — a preview that disagrees with what
    actually gets created is worse than no preview.
    """
    if routine is None:
        routine = await get_active_routine(session, user_id)
    if routine is None:
        return None

    monday, next_monday = week_bounds(any_day)
    occupied = await _days_with_routine_events(session, monday, next_monday, user_id)

    # Mirrors materialize_week's tag fallback: a block declaring no tags of its own
    # inherits a same-named task's, resolved read-only so preview stays a pure read
    # while still predicting the tags materialization will really assign.
    task_tags: dict[str, list[int]] = {}

    async def tags_for(block: RoutineBlock) -> list[int]:
        if block.tag_ids:
            return list(block.tag_ids)
        return await _resolve_inherited_tags(session, block.task_name, task_tags, user_id)

    rows: list[dict] = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        if day in occupied:
            continue
        for block in routine.blocks:
            if day.isoweekday() not in block.days:
                continue
            start = datetime.combine(day, block.start_time)
            end = datetime.combine(day, block.end_time)
            if end <= start:
                end += timedelta(days=1)
            rows.append(
                {
                    "task_name": block.task_name,
                    "start_at": start.isoformat(timespec="seconds"),
                    "end_at": end.isoformat(timespec="seconds"),
                    "tag_ids": await tags_for(block),
                    "routine_block_id": block.id,
                }
            )
    rows.sort(key=lambda r: r["start_at"])
    return monday, rows


async def _build_occurrence(
    session: AsyncSession,
    block: RoutineBlock,
    day: date,
    user_id: int | None,
    tag_cache: dict[str, list[int]],
) -> Event:
    """One routine occurrence of `block` on `day`, not yet added to the session.

    Shared by materializing a week and by applying a routine change, so both build
    occurrences identically: a block crossing midnight ends the next morning, and a
    block declaring no tags inherits its same-named task's (`_resolve_inherited_tags`).
    """
    start = datetime.combine(day, block.start_time)
    end = datetime.combine(day, block.end_time)
    if end <= start:  # crosses midnight
        end += timedelta(days=1)
    return Event(
        user_id=user_id,
        task_id=None,
        title=block.task_name,
        start_at=start,
        end_at=end,
        tag_ids=list(block.tag_ids)
        or await _resolve_inherited_tags(session, block.task_name, tag_cache, user_id),
        source=EventSource.ROUTINE,
        routine_block_id=block.id,
    )


async def _skip_matcher(
    session: AsyncSession,
    user_id: int | None,
    routine: Routine,
    start: date,
    end_exclusive: date,
):
    """Whether (block, day) was deleted or changed by the user, for days in
    [start, end_exclusive). Returns a predicate `is_skipped(block, day) -> bool`.

    A skip names the block it was recorded against. Within the routine being
    generated, match on that id. A skip recorded against ANOTHER version's block
    also matches a block here with the same task_name. Copying a version gives
    every block a new id, and already-generated weeks hold the old version's
    occurrences, so an id-only match let applying a new version bring back what the
    user deleted, or twin what they edited, under the old one. The name match is
    deliberately cross-version only: two same-named blocks in one routine (morning
    and afternoon "Work") must not suppress each other.
    """
    own_ids = {block.id for block in routine.blocks}
    rows = await session.execute(
        select(RoutineSkip.routine_block_id, RoutineSkip.day, RoutineBlock.task_name)
        .outerjoin(RoutineBlock, RoutineBlock.id == RoutineSkip.routine_block_id)
        .where(
            RoutineSkip.user_id == user_id,
            RoutineSkip.day >= start,
            RoutineSkip.day < end_exclusive,
        )
    )
    by_id: set[tuple[int, date]] = set()
    by_foreign_name: set[tuple[str, date]] = set()
    for block_id, day, task_name in rows.all():
        by_id.add((block_id, day))
        if block_id not in own_ids and task_name is not None:
            by_foreign_name.add((task_name, day))

    def is_skipped(block: RoutineBlock, day: date) -> bool:
        return (block.id, day) in by_id or (block.task_name, day) in by_foreign_name

    return is_skipped


async def materialize_week(
    session: AsyncSession, any_day: date, user_id: int | None, routine: Routine | None = None
) -> tuple[date, list[Event], list[date]]:
    """Create routine events for the week containing `any_day`, for one user.

    Days the routine already filled are skipped entirely, so a re-run is a no-op.
    Other events (manual, agent, synced) never block a day: the routine is a
    background layer and sits alongside them.

    Routine-born events mint no Task: they carry their own title (the block's
    task_name) and routine_block_id identifies them, so there is nothing left for
    a Task to do here except (read-only) donate its tags to an untagged block —
    see `_resolve_inherited_tags`.

    **The whole week's events land in a single commit.** Committing per event would
    let an interrupted run leave a day half-filled — and because the guard above skips
    any day holding a routine event, that day would then be skipped forever, permanently
    missing its remaining blocks. Task 13 runs this unattended from cron, so that
    failure mode has to be impossible rather than merely unlikely.
    """
    if routine is None:
        routine = await get_active_routine(session, user_id)
    if routine is None:
        raise NoActiveRoutine()

    monday, next_monday = week_bounds(any_day)
    occupied = await _days_with_routine_events(session, monday, next_monday, user_id)
    skipped = sorted(occupied)
    # An occurrence the user deleted stays deleted. A skip can only exist on a day
    # that was materialized, but if every event of that day was later deleted the
    # day reads as empty again — and must not get the skipped occurrence back.
    is_skipped = await _skip_matcher(session, user_id, routine, monday, next_monday)

    wanted: list[tuple[date, RoutineBlock]] = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        if day in occupied:
            continue
        for block in routine.blocks:
            if day.isoweekday() in block.days and not is_skipped(block, day):
                wanted.append((day, block))

    tag_cache: dict[str, list[int]] = {}
    created: list[Event] = []
    for day, block in wanted:
        event = await _build_occurrence(session, block, day, user_id, tag_cache)
        session.add(event)
        created.append(event)

    if created:
        await session.commit()

    return monday, created, skipped


# ---------------------------------------------------------------------------
# Saving a routine draft: replace the whole block set, optionally carrying the
# change onto already-generated weeks. One transaction — see replace_blocks.
# Spec: docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md


class BlockSetRejected(Exception):
    """The saved block set names a block id that is unknown, belongs to another
    routine, or appears twice. Nothing is changed."""


class ApplyRequiresActiveRoutine(Exception):
    """Only the active routine has occurrences on the calendar to update."""


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def replace_blocks(
    session: AsyncSession,
    routine_id: int,
    data: RoutineBlocksReplace,
    user_id: int,
    today: date,
) -> tuple[Routine, AppliedRange | None] | None:
    """Make `data.blocks` the routine's complete block set and, if `data.apply` is
    given, regenerate its occurrences over that range. None if the routine is not
    this user's.

    Everything is validated before anything is written, and the replacement plus the
    regeneration commit together: a failure part-way leaves the routine AND the
    calendar exactly as they were, never a changed routine over an unchanged week.
    """
    routine = await get_routine(session, routine_id, user_id)
    if routine is None:
        return None
    if data.apply is not None and not routine.is_active:
        raise ApplyRequiresActiveRoutine()
    existing = {block.id: block for block in routine.blocks}
    ids = [draft.id for draft in data.blocks if draft.id is not None]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    unknown = sorted({i for i in ids if i not in existing})
    if duplicated or unknown:
        raise BlockSetRejected(
            f"block ids not in this routine: {unknown}; repeated: {duplicated}"
        )
    await tag_service.assert_tags_exist(
        session, sorted({t for draft in data.blocks for t in draft.tag_ids}), user_id
    )

    try:
        keep = set(ids)
        for block in list(routine.blocks):
            if block.id not in keep:
                routine.blocks.remove(block)  # delete-orphan cascade removes the row
        for draft in data.blocks:
            fields = draft.model_dump(exclude={"id"})
            if draft.id is None:
                routine.blocks.append(RoutineBlock(**fields))
            else:
                for key, value in fields.items():
                    setattr(existing[draft.id], key, value)
        await session.flush()  # new blocks get their ids before occurrences cite them
        await touch_routine(session, routine.id)
        applied = (
            await _regenerate(session, routine, data.apply, user_id, today)
            if data.apply is not None
            else None
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    await session.refresh(routine)
    return routine, applied


async def _regenerate(
    session: AsyncSession,
    routine: Routine,
    apply: ApplyScope,
    user_id: int,
    today: date,
) -> AppliedRange:
    """Replace the routine occurrences on every day of the range that lies in an
    already-materialized week, leaving skipped and detached occurrences alone."""
    nothing = AppliedRange(start=None, end=None, deleted=0, created=0)
    first, last = (
        await session.execute(
            select(func.min(Event.start_at), func.max(Event.start_at)).where(
                Event.user_id == user_id, Event.source == EventSource.ROUTINE
            )
        )
    ).one()
    if apply.scope == "range":
        start, end = apply.start, apply.end
    elif first is None:
        return nothing
    elif apply.scope == "all":
        start, end = first.date(), last.date()
    else:  # from_today
        start, end = today, last.date()
    if end < start:
        return nothing

    # Every routine occurrence in the weeks the range touches — a week counts as
    # materialized if it holds any, from any routine version.
    window_start, window_end = _monday(start), _monday(end) + timedelta(days=7)
    rows = list(
        (
            await session.scalars(
                select(Event).where(
                    Event.user_id == user_id,
                    Event.source == EventSource.ROUTINE,
                    Event.start_at >= datetime.combine(window_start, datetime.min.time()),
                    Event.start_at < datetime.combine(window_end, datetime.min.time()),
                )
            )
        ).all()
    )
    materialized = {_monday(e.start_at.date()) for e in rows}
    days = [
        start + timedelta(days=offset)
        for offset in range((end - start).days + 1)
        if _monday(start + timedelta(days=offset)) in materialized
    ]
    if not days:
        return nothing
    in_range = set(days)

    # A detached occurrence is kept as is (never deleted), and the skip it recorded
    # at its ORIGINAL day keeps that day from regenerating a twin. Its current day,
    # if it was moved, still regenerates its own occurrence.
    is_skipped = await _skip_matcher(
        session, user_id, routine, days[0], days[-1] + timedelta(days=1)
    )
    deleted = 0
    for event in rows:
        if event.start_at.date() in in_range and not event.routine_detached:
            await session.delete(event)
            deleted += 1

    created = 0
    tag_cache: dict[str, list[int]] = {}
    for day in days:
        for block in routine.blocks:
            if day.isoweekday() not in block.days:
                continue
            if is_skipped(block, day):
                continue
            session.add(await _build_occurrence(session, block, day, user_id, tag_cache))
            created += 1
    return AppliedRange(start=days[0], end=days[-1], deleted=deleted, created=created)
