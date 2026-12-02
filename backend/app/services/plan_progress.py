"""What a plan's tasks mean as of a given day.

Pure: no ORM, no clock. Callers gather the facts about each task and its card
(`plans.load_facts`) and pass the day they are asking about, so every rule here
is testable on its own and a finished plan can be read "as of" the day it closed
instead of today.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

DEFAULT_MINUTES = 60

ON_TRACK_AT = 0.8
AT_RISK_AT = 0.5

# Without phases, a check-in is expected once a week.
CHECK_IN_EVERY_DAYS = 7


@dataclass(frozen=True)
class TaskFacts:
    id: int
    # The planned day (the task's due date); None if it was cleared elsewhere.
    day: date | None
    planned_time: time | None
    minutes: int | None
    done: bool
    # Decided by the caller, which knows whether the plan is open or finished.
    skipped: bool
    # The earliest kind="task" card, if any.
    card_start: datetime | None
    card_end: datetime | None


def effective_slot(
    fact: TaskFacts, default_start: time | None = None, default_minutes: int | None = None
) -> tuple[date | None, datetime | None, datetime | None]:
    """Where the task actually sits: on its card if it has one (a card dragged on
    the calendar drags the session with it), otherwise on its planned day at its
    own time or the plan's default."""
    if fact.card_start is not None and fact.card_end is not None:
        return fact.card_start.date(), fact.card_start, fact.card_end
    if fact.day is None:
        return None, None, None
    start_time = fact.planned_time or default_start
    if start_time is None:
        return fact.day, None, None
    minutes = fact.minutes or default_minutes or DEFAULT_MINUTES
    start = datetime.combine(fact.day, start_time)
    return fact.day, start, start + timedelta(minutes=minutes)


def task_state(fact: TaskFacts, plan_status: str, as_of: date) -> str:
    """The spec's state table, first match wins."""
    if fact.done:
        return "done"
    if fact.skipped:
        return "skipped"
    day, _, _ = effective_slot(fact)
    if plan_status in ("active", "done") and day is not None and day < as_of:
        return "missed"
    if fact.card_start is not None:
        return "scheduled"
    return "planned"


def phase_for(day: date | None, phases: list[dict]) -> str | None:
    if day is None:
        return None
    for phase in phases:
        if date.fromisoformat(phase["start_date"]) <= day <= date.fromisoformat(phase["end_date"]):
            return phase["id"]
    return None


def progress(facts: list[TaskFacts], plan_status: str, as_of: date, phases: list[dict]) -> dict:
    """Counts over the plan's tasks. Skipped tasks are in no denominator; they are
    reported on their own so a plan cannot look healthy by skipping."""
    total = done = skipped = due = done_and_due = 0
    per_phase = {phase["id"]: {"id": phase["id"], "done": 0, "total": 0} for phase in phases}

    for fact in facts:
        state = task_state(fact, plan_status, as_of)
        if state == "skipped":
            skipped += 1
            continue
        total += 1
        day, _, _ = effective_slot(fact)
        is_done = state == "done"
        # Due is what the state already decided: done, or past its day in a plan
        # that is on the calendar. A draft's past tasks are not due.
        is_due = is_done or state == "missed"
        done += is_done
        due += is_due
        done_and_due += is_done and is_due
        phase_id = phase_for(day, phases)
        if phase_id is not None:
            per_phase[phase_id]["total"] += 1
            per_phase[phase_id]["done"] += is_done

    return {
        "total": total,
        "done": done,
        "skipped": skipped,
        "due": due,
        "missed": due - done_and_due,
        "adherence": done_and_due / due if due else 1.0,
        "phases": list(per_phase.values()),
        "current_phase_id": phase_for(as_of, phases),
    }


def health(adherence: float, plan_status: str) -> str | None:
    if plan_status != "active":
        return None
    if adherence >= ON_TRACK_AT:
        return "on_track"
    if adherence >= AT_RISK_AT:
        return "at_risk"
    return "off_track"


def snapshot(prog: dict, plan_status_for_health: str = "active") -> dict:
    """The numbers worth freezing: on a check-in, and on a plan when it finishes."""
    return {
        "done": prog["done"],
        "due": prog["due"],
        "missed": prog["missed"],
        "skipped": prog["skipped"],
        "total": prog["total"],
        "adherence": prog["adherence"],
        "health": health(prog["adherence"], plan_status_for_health),
    }


def check_in_due(
    plan_status: str,
    phases: list[dict],
    checkin_days: list[date],
    start_date: date | None,
    as_of: date,
) -> bool:
    if plan_status != "active":
        return False
    latest = max(checkin_days, default=None)
    if phases:
        ended = [
            date.fromisoformat(p["end_date"])
            for p in phases
            if date.fromisoformat(p["end_date"]) < as_of
        ]
        if not ended:
            return False
        last_end = max(ended)
        return latest is None or latest <= last_end
    if start_date is None or (as_of - start_date).days < CHECK_IN_EVERY_DAYS:
        return False
    return latest is None or (as_of - latest).days >= CHECK_IN_EVERY_DAYS
