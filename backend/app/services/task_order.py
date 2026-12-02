"""Manual (drag) task order, stored as a float `Task.sort_order` per user.

A task dropped between two neighbours takes the midpoint of their keys. Repeated
inserts into one gap eventually exhaust float precision, so once the gap falls
below `MIN_GAP` the user's whole list is renumbered 1.0..n. Archived tasks keep
their keys and positions, so the order stays total.
"""

from sqlalchemy import func, select
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Task

MIN_GAP = 1e-6


async def next_sort_order(session: AsyncSession, user_id: int) -> float:
    top = await session.scalar(
        select(func.max(Task.sort_order)).where(Task.user_id == user_id)
    )
    return 1.0 if top is None else top + 1.0


async def _neighbour(
    session: AsyncSession, user_id: int, task: Task, anchor: Task, *, forward: bool
) -> Task | None:
    """The task next to `anchor` in `(sort_order, id)` order, never `task` itself."""
    key = (Task.sort_order, Task.id)
    stmt = select(Task).where(Task.user_id == user_id)
    if task.id is not None:
        stmt = stmt.where(Task.id != task.id)
    if forward:
        stmt = stmt.where(
            (Task.sort_order > anchor.sort_order)
            | ((Task.sort_order == anchor.sort_order) & (Task.id > anchor.id))
        ).order_by(*key)
    else:
        stmt = stmt.where(
            (Task.sort_order < anchor.sort_order)
            | ((Task.sort_order == anchor.sort_order) & (Task.id < anchor.id))
        ).order_by(Task.sort_order.desc(), Task.id.desc())
    return (await session.scalars(stmt.limit(1))).first()


async def _renumber(
    session: AsyncSession,
    user_id: int,
    task: Task,
    *,
    after: Task | None,
    before: Task | None,
) -> None:
    stmt = select(Task).where(Task.user_id == user_id)
    if task.id is not None:
        stmt = stmt.where(Task.id != task.id)
    others = list((await session.scalars(stmt.order_by(Task.sort_order, Task.id))).all())
    if after is not None:
        at = next(i for i, t in enumerate(others) if t.id == after.id) + 1
    else:
        at = next(i for i, t in enumerate(others) if t.id == before.id)
    others.insert(at, task)
    for position, t in enumerate(others, start=1):
        t.sort_order = float(position)
        if t is not task:
            # Renumbering is bookkeeping for the tasks the user did not touch: pin
            # updated_at to its current value so `onupdate` does not rewrite it. Only
            # the moved task's own bump ("reordering is a modification") remains.
            flag_modified(t, "updated_at")


async def place(
    session: AsyncSession,
    user_id: int,
    task: Task,
    *,
    after: Task | None,
    before: Task | None,
) -> None:
    """Put `task` directly after `after` and/or directly before `before`.

    Does not commit; the caller's transaction covers any renumbering.
    """
    if after is None and before is None:
        raise ValueError("place needs at least one neighbour")
    if after is not None:
        lo = after.sort_order
        if before is not None:
            hi = before.sort_order
        else:
            nxt = await _neighbour(session, user_id, task, after, forward=True)
            hi = nxt.sort_order if nxt is not None else lo + 1.0
    else:
        hi = before.sort_order
        prev = await _neighbour(session, user_id, task, before, forward=False)
        lo = prev.sort_order if prev is not None else hi - 1.0

    if hi - lo < MIN_GAP:
        await _renumber(session, user_id, task, after=after, before=before)
    else:
        task.sort_order = (lo + hi) / 2.0
