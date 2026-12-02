"""Bridges the database to the pure analytics module."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Rule, Task
from app.services import events as event_service
from app.services import rules as rule_service
from app.services import tasks as task_service
from app.services.analytics import Evaluation, EventSlice, evaluate


class NoActiveRule(Exception):
    """Raised when an evaluation is requested but no rule has ever been created."""


class RuleNotFound(Exception):
    """Raised when an explicit rule_id names a rule that does not exist.

    Distinct from NoActiveRule on purpose: telling a client with a typo'd rule_id
    to "create a rule first" sends them chasing a problem they do not have.
    """


class InvalidPeriod(Exception):
    """Raised when period_end is not strictly after period_start."""


def task_slice(task: Task) -> EventSlice | None:
    """A timed task as analytics sees it, or None for an untimed one. Its id is the
    task's id negated, so it can never collide with an event's in overlap pairs."""
    window = task_service.task_window(task)
    if window is None:
        return None
    return EventSlice(id=-task.id, start_at=window[0], end_at=window[1], tag_ids=tuple(task.tag_ids))


def to_slice(event: Event) -> EventSlice:
    return EventSlice(
        id=event.id,
        start_at=event.start_at,
        end_at=event.end_at,
        tag_ids=tuple(event.tag_ids),
    )


async def evaluate_period(
    session: AsyncSession,
    period_start: datetime,
    period_end: datetime,
    user_id: int,
    rule_id: int | None = None,
) -> tuple[Evaluation, Rule]:
    if period_end <= period_start:
        raise InvalidPeriod()
    if rule_id is None:
        rule = await rule_service.get_active_rule(session, user_id)
        if rule is None:
            raise NoActiveRule()
    else:
        rule = await rule_service.get_rule(session, rule_id, user_id)
        if rule is None:
            raise RuleNotFound(rule_id)

    rows = await event_service.list_events(
        session, user_id, start=period_start, end=period_end
    )
    # All-day items are day markers (holidays, "no school"), not allocated time —
    # counting one would pour 1440 untagged minutes into the denominator and bend
    # every share in the rule readout.
    slices = [to_slice(e) for e in rows if not e.all_day]
    # Timed tasks are time too (the user's decision): a planned slot counts with its
    # tags, finished or not, exactly as an event does.
    for task in await task_service.list_timed_tasks(session, user_id, period_start, period_end):
        slices.append(task_slice(task))
    return evaluate(slices, rule_service.to_spec(rule), period_start, period_end), rule
