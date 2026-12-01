"""What a plan's items mean as of a given day.

Pure: no ORM, no clock. Callers gather the facts about each item's task and
card (`plans.load_facts`) and pass the day they are asking about, so every rule
here is testable on its own and a finished plan can be read "as of" the day it
closed instead of today.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

DEFAULT_MINUTES = 60

ON_TRACK_AT = 0.8
AT_RISK_AT = 0.5

# Without phases, a check-in is expected once a week.
CHECK_IN_EVERY_DAYS = 7


@dataclass(frozen=True)
class ItemFacts:
    id: int
    kind: str
    skipped: bool
    day: date
    start_time: time | None
    duration_minutes: int | None
    # The item's task exists and has not been let go of (archived without ever
    # being done). A task done and later archived is still live and still done.
    has_live_task: bool
    task_done: bool
    # The earliest kind="task" card of the live task, if any.
    card_start: datetime | None
    card_end: datetime | None
    card_complete: bool


def effective_slot(
    item: ItemFacts, default_start: time | None, default_minutes: int | None
) -> tuple[date, datetime | None, datetime | None]:
    """Where the item actually sits: on its card if it has one (a card dragged on
    the calendar drags the item with it), otherwise on its planned day at its own
    time or the plan's default."""
    if item.card_start is not None and item.card_end is not None:
        return item.card_start.date(), item.card_start, item.card_end
    start_time = item.start_time or default_start
    if start_time is None:
        return item.day, None, None
    minutes = item.duration_minutes or default_minutes or DEFAULT_MINUTES
    start = datetime.combine(item.day, start_time)
    return item.day, start, start + timedelta(minutes=minutes)


def item_state(
    item: ItemFacts,
    plan_status: str,
    as_of: date,
    default_start: time | None,
    default_minutes: int | None,
) -> str:
    """The spec's state table, first match wins."""
    if item.kind == "rest":
        return "rest"
    if item.task_done:
        return "done"
    if item.skipped:
        return "skipped"
    day, _, _ = effective_slot(item, default_start, default_minutes)
    if plan_status in ("active", "done") and day < as_of:
        return "missed"
    if item.card_start is not None and not item.card_complete:
        return "scheduled"
    return "planned"


def phase_for(day: date, phases: list[dict]) -> str | None:
    for phase in phases:
        if date.fromisoformat(phase["start_date"]) <= day <= date.fromisoformat(phase["end_date"]):
            return phase["id"]
    return None


def progress(
    items: list[ItemFacts],
    plan_status: str,
    as_of: date,
    phases: list[dict],
    default_start: time | None,
    default_minutes: int | None,
) -> dict:
    """Counts over session items. Rest and skipped items are in no denominator;
    skipped is reported on its own so a plan cannot look healthy by skipping."""
    total = done = skipped = due = done_and_due = 0
    per_phase = {phase["id"]: {"id": phase["id"], "done": 0, "total": 0} for phase in phases}

    for item in items:
        if item.kind == "rest":
            continue
        state = item_state(item, plan_status, as_of, default_start, default_minutes)
        if state == "skipped":
            skipped += 1
            continue
        total += 1
        day, _, _ = effective_slot(item, default_start, default_minutes)
        is_done = state == "done"
        # Due is what the state already decided: done, or past its day in a plan
        # that is on the calendar. A draft's past items are not due — counting
        # them would report "missed" sessions the state calls "planned".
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
