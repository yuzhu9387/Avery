"""The pure derivations behind every number and label the Plans pages show.

No database and no clock: every case builds its facts by hand and passes the
day it is "as of", so each rule in the spec's state table is pinned on its own.
"""

from datetime import date, datetime, time

from app.services.plan_progress import (
    ItemFacts,
    check_in_due,
    effective_slot,
    health,
    item_state,
    phase_for,
    progress,
    snapshot,
)

AS_OF = date(2026, 12, 10)
PAST = date(2026, 12, 3)
FUTURE = date(2026, 12, 15)


def _item(id=1, **over) -> ItemFacts:
    base = dict(
        id=id, kind="session", skipped=False, day=FUTURE,
        start_time=None, duration_minutes=None,
        has_live_task=False, task_done=False,
        card_start=None, card_end=None, card_complete=False,
    )
    base.update(over)
    return ItemFacts(**base)


def _card(day: date, hour=8, minutes=60) -> dict:
    start = datetime.combine(day, time(hour, 0))
    return dict(
        has_live_task=True,
        card_start=start,
        card_end=start.replace(hour=hour + minutes // 60, minute=minutes % 60),
    )


def _state(item: ItemFacts, status="active", as_of=AS_OF) -> str:
    return item_state(item, status, as_of, None, None)


# ---------------------------------------------------------------- item state


def test_rest_is_rest_whatever_else_is_true():
    assert _state(_item(kind="rest", day=PAST, skipped=True)) == "rest"


def test_done_when_the_task_is_done():
    assert _state(_item(day=PAST, task_done=True, **_card(PAST))) == "done"


def test_done_task_with_no_card_is_still_done():
    # Ticked on the Tasks page, or its card deleted on the calendar afterwards:
    # the session happened either way.
    assert _state(_item(day=PAST, has_live_task=True, task_done=True)) == "done"


def test_done_beats_skipped():
    assert _state(_item(day=PAST, skipped=True, has_live_task=True, task_done=True)) == "done"


def test_skipped_beats_missed():
    assert _state(_item(day=PAST, skipped=True)) == "skipped"


def test_missed_when_its_day_has_passed():
    assert _state(_item(day=PAST, **_card(PAST))) == "missed"
    assert _state(_item(day=PAST)) == "missed"


def test_today_is_not_missed_yet():
    assert _state(_item(day=AS_OF, **_card(AS_OF))) == "scheduled"


def test_a_draft_never_has_missed():
    assert _state(_item(day=PAST), status="draft") == "planned"


def test_a_done_plan_reports_missed():
    assert _state(_item(day=PAST), status="done") == "missed"


def test_scheduled_when_it_has_an_open_card():
    assert _state(_item(**_card(FUTURE))) == "scheduled"


def test_planned_without_a_task_or_without_a_card():
    assert _state(_item()) == "planned"
    assert _state(_item(has_live_task=True)) == "planned"


def test_state_follows_the_card_not_the_planned_day():
    # Planned for last week, dragged to next week on the calendar.
    assert _state(_item(day=PAST, **_card(FUTURE))) == "scheduled"


# ------------------------------------------------------------ effective slot


def test_effective_slot_prefers_the_card():
    item = _item(day=PAST, start_time=time(6, 0), duration_minutes=30, **_card(FUTURE))
    day, start, end = effective_slot(item, time(7, 0), 45)
    assert day == FUTURE
    assert start == datetime(2026, 12, 15, 8, 0)
    assert end == datetime(2026, 12, 15, 9, 0)


def test_effective_slot_uses_the_items_own_time():
    item = _item(start_time=time(6, 0), duration_minutes=30)
    assert effective_slot(item, time(7, 0), 45) == (
        FUTURE, datetime(2026, 12, 15, 6, 0), datetime(2026, 12, 15, 6, 30),
    )


def test_effective_slot_falls_back_to_the_plan_default():
    assert effective_slot(_item(), time(7, 0), 45) == (
        FUTURE, datetime(2026, 12, 15, 7, 0), datetime(2026, 12, 15, 7, 45),
    )


def test_effective_slot_defaults_to_sixty_minutes():
    _, start, end = effective_slot(_item(start_time=time(23, 30)), None, None)
    assert start == datetime(2026, 12, 15, 23, 30)
    assert end == datetime(2026, 12, 16, 0, 30)


def test_effective_slot_with_no_time_anywhere():
    assert effective_slot(_item(), None, None) == (FUTURE, None, None)


# ------------------------------------------------------------------ progress


def _progress(items, status="active", phases=(), as_of=AS_OF) -> dict:
    return progress(items, status, as_of, list(phases), None, None)


def test_progress_excludes_rest_and_skipped():
    items = [
        _item(1, day=PAST, has_live_task=True, task_done=True),
        _item(2, day=PAST),
        _item(3, day=PAST, skipped=True),
        _item(4, day=FUTURE),
        _item(5, day=PAST, kind="rest"),
    ]
    result = _progress(items)
    assert result["total"] == 3
    assert result["done"] == 1
    assert result["skipped"] == 1
    assert result["due"] == 2
    assert result["missed"] == 1
    assert result["adherence"] == 0.5


def test_done_in_the_future_counts_as_due_and_done():
    result = _progress([_item(1, day=FUTURE, has_live_task=True, task_done=True)])
    assert (result["done"], result["due"], result["adherence"]) == (1, 1, 1.0)


def test_nothing_due_is_full_adherence():
    result = _progress([])
    assert result == {
        "total": 0, "done": 0, "skipped": 0, "due": 0, "missed": 0,
        "adherence": 1.0, "phases": [], "current_phase_id": None,
    }
    assert health(result["adherence"], "active") == "on_track"


def test_per_phase_counts_and_current_phase():
    phases = [
        {"id": "a", "name": "W01", "theme": "", "start_date": "2026-12-01", "end_date": "2026-12-06"},
        {"id": "b", "name": "W02", "theme": "", "start_date": "2026-12-07", "end_date": "2026-12-13"},
    ]
    items = [
        _item(1, day=date(2026, 12, 2), has_live_task=True, task_done=True),
        _item(2, day=date(2026, 12, 3)),
        _item(3, day=date(2026, 12, 4), kind="rest"),
        _item(4, day=date(2026, 12, 9), skipped=True),
        _item(5, day=date(2026, 12, 11)),
        _item(6, day=date(2027, 1, 20)),
    ]
    result = _progress(items, phases=phases)
    assert result["phases"] == [
        {"id": "a", "done": 1, "total": 2},
        {"id": "b", "done": 0, "total": 1},
    ]
    assert result["current_phase_id"] == "b"


def test_phase_for():
    phases = [{"id": "a", "start_date": "2026-12-01", "end_date": "2026-12-06"}]
    assert phase_for(date(2026, 12, 1), phases) == "a"
    assert phase_for(date(2026, 12, 6), phases) == "a"
    assert phase_for(date(2026, 12, 7), phases) is None


# -------------------------------------------------------------------- health


def test_health_edges():
    assert health(1.0, "active") == "on_track"
    assert health(0.8, "active") == "on_track"
    assert health(0.79, "active") == "at_risk"
    assert health(0.5, "active") == "at_risk"
    assert health(0.49, "active") == "off_track"


def test_health_is_only_for_active_plans():
    assert health(1.0, "draft") is None
    assert health(0.2, "done") is None


def test_snapshot_keeps_the_seven_numbers():
    snap = snapshot(_progress([_item(1, day=PAST), _item(2, day=PAST, has_live_task=True, task_done=True)]))
    assert snap == {
        "done": 1, "due": 2, "missed": 1, "skipped": 0, "total": 2,
        "adherence": 0.5, "health": "at_risk",
    }


# -------------------------------------------------------------- check-in due


PHASES = [
    {"id": "a", "start_date": "2026-12-01", "end_date": "2026-12-06"},
    {"id": "b", "start_date": "2026-12-07", "end_date": "2026-12-13"},
]


def _due(checkins=(), phases=PHASES, status="active", start=date(2026, 12, 1), as_of=AS_OF):
    return check_in_due(status, list(phases), list(checkins), start, as_of)


def test_check_in_due_when_a_phase_ended_with_no_check_in_since():
    assert _due() is True


def test_a_check_in_on_the_phases_last_day_does_not_count():
    assert _due([date(2026, 12, 6)]) is True


def test_a_check_in_after_the_phase_ended_settles_it():
    assert _due([date(2026, 12, 7)]) is False


def test_no_phase_has_ended_yet():
    assert _due(as_of=date(2026, 12, 4)) is False
    # The phase's own last day is not "ended" yet.
    assert _due(as_of=date(2026, 12, 6)) is False


def test_check_in_due_only_for_active_plans():
    assert _due(status="draft") is False
    assert _due(status="done") is False


def test_without_phases_it_is_weekly():
    assert _due(phases=[], as_of=date(2026, 12, 7)) is False
    assert _due(phases=[], as_of=date(2026, 12, 8)) is True
    assert _due([date(2026, 12, 5)], phases=[], as_of=date(2026, 12, 8)) is False
    assert _due([date(2026, 12, 1)], phases=[], as_of=date(2026, 12, 8)) is True


def test_without_phases_or_a_start_date_it_is_never_due():
    assert _due(phases=[], start=None) is False


def test_a_draft_has_nothing_due_or_missed():
    # The counts must agree with the state: a draft is not on the calendar, so a
    # past item in it is "planned", not missed — and not due either.
    result = _progress([_item(1, day=PAST), _item(2, day=PAST, has_live_task=True, task_done=True)], status="draft")
    assert (result["due"], result["missed"], result["done"]) == (1, 0, 1)
