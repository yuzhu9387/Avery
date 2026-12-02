"""The pure derivations behind every number and label the Plans pages show.

No database and no clock: every case builds its facts by hand and passes the
day it is "as of", so each rule in the spec's state table is pinned on its own.
"""

from datetime import date, datetime, time, timedelta

from app.services.plan_progress import (
    TaskFacts,
    check_in_due,
    effective_slot,
    health,
    phase_for,
    progress,
    snapshot,
    task_state,
)

AS_OF = date(2026, 12, 10)
PAST = date(2026, 12, 3)
FUTURE = date(2026, 12, 15)


def _task(id=1, **over) -> TaskFacts:
    base = dict(
        id=id, day=FUTURE, time=None, minutes=None,
        done=False, skipped=False, on_calendar=False, placed=False,
    )
    base.update(over)
    return TaskFacts(**base)


def _card(day: date, hour=8, minutes=60) -> dict:
    """Placed on the calendar on `day` at `hour` for `minutes`."""
    return dict(day=day, time=time(hour, 0), minutes=minutes, on_calendar=True, placed=True)


def _state(fact: TaskFacts, status="active", as_of=AS_OF) -> str:
    return task_state(fact, status, as_of)


# ---------------------------------------------------------------- task state


def test_done_beats_everything():
    assert _state(_task(done=True, skipped=True, **_card(PAST))) == "done"


def test_done_with_no_card_is_still_done():
    assert _state(_task(day=PAST, done=True)) == "done"


def test_skipped_beats_missed():
    assert _state(_task(day=PAST, skipped=True)) == "skipped"


def test_past_and_not_done_is_missed_in_an_active_plan():
    assert _state(_task(day=PAST)) == "missed"
    assert _state(_task(**_card(PAST))) == "missed"


def test_a_finished_plan_still_reads_missed():
    assert _state(_task(day=PAST), status="done") == "missed"


def test_a_draft_never_misses():
    assert _state(_task(day=PAST), status="draft") == "planned"


def test_an_undated_task_is_never_missed():
    assert _state(_task(day=None)) == "planned"


def test_a_card_ahead_is_scheduled():
    assert _state(_task(**_card(FUTURE))) == "scheduled"


def test_no_card_ahead_is_planned():
    assert _state(_task()) == "planned"


def test_today_is_not_missed():
    assert _state(_task(day=AS_OF)) == "planned"


def test_a_placed_session_moved_into_the_past_is_missed():
    assert _state(_task(**_card(PAST))) == "missed"


def test_placed_without_a_time_is_still_scheduled():
    assert _state(_task(day=FUTURE, on_calendar=True)) == "scheduled"


# ---------------------------------------------------------- effective slot


def test_effective_slot_of_a_placed_session():
    day, start, end = effective_slot(_task(**_card(PAST, hour=7)))
    assert day == PAST
    assert start == datetime(2026, 12, 3, 7, 0)
    assert end == datetime(2026, 12, 3, 8, 0)


def test_effective_slot_uses_its_time_then_the_default():
    fact = _task(day=FUTURE, time=time(6, 30), minutes=45)
    assert effective_slot(fact)[1:] == (datetime(2026, 12, 15, 6, 30), datetime(2026, 12, 15, 7, 15))
    untimed = _task(day=FUTURE)
    assert effective_slot(untimed, time(8, 0), 30)[1:] == (
        datetime(2026, 12, 15, 8, 0),
        datetime(2026, 12, 15, 8, 30),
    )
    assert effective_slot(untimed) == (FUTURE, None, None)
    # A time with no length runs the calendar's default task length.
    assert effective_slot(_task(day=FUTURE, time=time(6, 0)))[2] == datetime(2026, 12, 15, 6, 30)


def test_effective_slot_of_an_undated_task():
    assert effective_slot(_task(day=None)) == (None, None, None)


# ------------------------------------------------------------------ progress


PHASES = [
    {"id": "p1", "name": "Base", "start_date": "2026-12-01", "end_date": "2026-12-06"},
    {"id": "p2", "name": "Build", "start_date": "2026-12-07", "end_date": "2026-12-20"},
]


def test_progress_counts():
    facts = [
        _task(1, day=PAST, done=True),
        _task(2, day=PAST),  # missed
        _task(3, day=PAST, skipped=True),
        _task(4, **_card(FUTURE)),
        _task(5, day=None),
    ]
    prog = progress(facts, "active", AS_OF, PHASES)
    assert prog["total"] == 4
    assert prog["done"] == 1
    assert prog["skipped"] == 1
    assert prog["due"] == 2
    assert prog["missed"] == 1
    assert prog["adherence"] == 0.5
    assert prog["current_phase_id"] == "p2"
    assert {p["id"]: (p["done"], p["total"]) for p in prog["phases"]} == {
        "p1": (1, 2),
        "p2": (0, 1),
    }


def test_progress_of_a_draft_has_nothing_due():
    prog = progress([_task(1, day=PAST), _task(2)], "draft", AS_OF, [])
    assert prog["due"] == 0
    assert prog["adherence"] == 1.0


def test_phase_counts_follow_the_day_it_sits_on():
    prog = progress([_task(1, **_card(date(2026, 12, 8)))], "active", AS_OF, PHASES)
    assert {p["id"]: p["total"] for p in prog["phases"]} == {"p1": 0, "p2": 1}


def test_phase_for():
    assert phase_for(date(2026, 12, 6), PHASES) == "p1"
    assert phase_for(date(2026, 12, 7), PHASES) == "p2"
    assert phase_for(date(2026, 12, 21), PHASES) is None
    assert phase_for(None, PHASES) is None


# -------------------------------------------------------- health, snapshot


def test_health_thresholds():
    assert health(0.8, "active") == "on_track"
    assert health(0.79, "active") == "at_risk"
    assert health(0.5, "active") == "at_risk"
    assert health(0.49, "active") == "off_track"
    assert health(0.1, "draft") is None
    assert health(0.1, "done") is None


def test_snapshot_keeps_the_numbers():
    prog = progress([_task(1, day=PAST, done=True), _task(2, day=PAST)], "active", AS_OF, [])
    assert snapshot(prog) == {
        "done": 1, "due": 2, "missed": 1, "skipped": 0, "total": 2,
        "adherence": 0.5, "health": "at_risk",
    }


# ----------------------------------------------------------- check-in due


def test_check_in_due_after_a_phase_ends():
    assert check_in_due("active", PHASES, [], None, AS_OF) is True
    assert check_in_due("active", PHASES, [date(2026, 12, 8)], None, AS_OF) is False
    assert check_in_due("active", PHASES, [date(2026, 12, 6)], None, AS_OF) is True
    assert check_in_due("draft", PHASES, [], None, AS_OF) is False


def test_check_in_due_weekly_without_phases():
    start = AS_OF - timedelta(days=10)
    assert check_in_due("active", [], [], start, AS_OF) is True
    assert check_in_due("active", [], [AS_OF - timedelta(days=3)], start, AS_OF) is False
    assert check_in_due("active", [], [], AS_OF - timedelta(days=3), AS_OF) is False


def test_a_placed_session_without_a_time_never_shows_the_default_even_when_skipped():
    # Skipped (archived) it is off the calendar but still placed: the plan's
    # default time is only a preview of what Put on calendar would give.
    skipped = _task(day=FUTURE, skipped=True, placed=True, on_calendar=False)
    assert effective_slot(skipped, time(7, 0), 60) == (FUTURE, None, None)
