"""Pure date math for repeat rules: which index dates a pattern produces."""

from datetime import date

import pytest

from app.services.recurrence import Pattern, dates_between, matches, validate


def P(freq="daily", interval=1, weekdays=(), month_day=None, starts_on=date(2026, 12, 2), until=None):
    return Pattern(
        freq=freq, interval=interval, weekdays=tuple(weekdays), month_day=month_day,
        starts_on=starts_on, until=until,
    )


def test_daily_every_day():
    got = dates_between(P(), date(2026, 12, 1), date(2026, 12, 6))
    assert got == [date(2026, 12, d) for d in (2, 3, 4, 5)]


def test_daily_every_three_days():
    got = dates_between(P(interval=3), date(2026, 12, 1), date(2026, 12, 15))
    assert got == [date(2026, 12, d) for d in (2, 5, 8, 11, 14)]
    # The phase is anchored on starts_on, not on the window.
    assert dates_between(P(interval=3), date(2026, 12, 6), date(2026, 12, 12)) == [
        date(2026, 12, 8), date(2026, 12, 11)
    ]


def test_weekly_on_chosen_weekdays():
    # 2026-12-02 is a Wednesday.
    rule = P(freq="weekly", weekdays=(1, 3, 5))
    got = dates_between(rule, date(2026, 11, 30), date(2026, 12, 14))
    assert got == [date(2026, 12, d) for d in (2, 4, 7, 9, 11)]


def test_weekly_every_two_weeks_counts_from_start_monday():
    # Starts Wed Dec 2; its week's Monday is Nov 30. Every other week: weeks of
    # Nov 30, Dec 14, Dec 28 — and the Monday of the start week is before
    # starts_on so it is not produced.
    rule = P(freq="weekly", interval=2, weekdays=(1, 3))
    got = dates_between(rule, date(2026, 11, 1), date(2027, 1, 5))
    assert got == [
        date(2026, 12, 2), date(2026, 12, 14), date(2026, 12, 16),
        date(2026, 12, 28), date(2026, 12, 30),
    ]


def test_weekly_never_before_starts_on():
    rule = P(freq="weekly", weekdays=(1,))
    assert not matches(rule, date(2026, 11, 30))
    assert matches(rule, date(2026, 12, 7))


def test_weekly_sunday_is_seven():
    rule = P(freq="weekly", weekdays=(7,))
    assert dates_between(rule, date(2026, 12, 1), date(2026, 12, 14)) == [
        date(2026, 12, 6), date(2026, 12, 13)
    ]


def test_monthly_31st_skips_short_months():
    rule = P(freq="monthly", month_day=31, starts_on=date(2026, 1, 31))
    got = dates_between(rule, date(2026, 1, 1), date(2027, 1, 1))
    assert got == [
        date(2026, 1, 31), date(2026, 3, 31), date(2026, 5, 31), date(2026, 7, 31),
        date(2026, 8, 31), date(2026, 10, 31), date(2026, 12, 31),
    ]


def test_monthly_29th_in_leap_and_common_february():
    rule = P(freq="monthly", month_day=29, starts_on=date(2027, 1, 29))
    got = dates_between(rule, date(2027, 1, 1), date(2028, 4, 1))
    assert date(2027, 2, 28) not in got and date(2027, 3, 1) not in got
    assert date(2028, 2, 29) in got
    assert len(got) == 14  # 15 months, one (Feb 2027) skipped


def test_monthly_every_two_months():
    rule = P(freq="monthly", interval=2, month_day=15, starts_on=date(2026, 11, 15))
    got = dates_between(rule, date(2026, 11, 1), date(2027, 6, 1))
    assert got == [date(2026, 11, 15), date(2027, 1, 15), date(2027, 3, 15), date(2027, 5, 15)]


def test_monthly_day_before_starts_on_in_first_month_is_not_produced():
    rule = P(freq="monthly", month_day=1, starts_on=date(2026, 12, 2))
    assert dates_between(rule, date(2026, 12, 1), date(2027, 2, 2)) == [
        date(2027, 1, 1), date(2027, 2, 1)
    ]


def test_until_is_inclusive():
    rule = P(until=date(2026, 12, 4))
    assert dates_between(rule, date(2026, 12, 1), date(2027, 1, 1)) == [
        date(2026, 12, 2), date(2026, 12, 3), date(2026, 12, 4)
    ]
    assert matches(rule, date(2026, 12, 4))
    assert not matches(rule, date(2026, 12, 5))


def test_window_is_half_open():
    assert dates_between(P(), date(2026, 12, 3), date(2026, 12, 3)) == []
    assert dates_between(P(), date(2026, 12, 3), date(2026, 12, 4)) == [date(2026, 12, 3)]


def test_year_boundary():
    rule = P(freq="weekly", weekdays=(5,), starts_on=date(2026, 12, 25))
    assert dates_between(rule, date(2026, 12, 20), date(2027, 1, 10)) == [
        date(2026, 12, 25), date(2027, 1, 1), date(2027, 1, 8)
    ]


def test_matches_agrees_with_dates_between():
    rules = [
        P(), P(interval=4), P(freq="weekly", interval=3, weekdays=(2, 6)),
        P(freq="monthly", month_day=30, interval=1, starts_on=date(2026, 1, 30)),
        P(freq="monthly", interval=5, month_day=2, until=date(2028, 1, 1)),
    ]
    lo, hi = date(2025, 12, 1), date(2028, 3, 1)
    for rule in rules:
        listed = set(dates_between(rule, lo, hi))
        day = lo
        while day < hi:
            assert matches(rule, day) == (day in listed), (rule, day)
            day = date.fromordinal(day.toordinal() + 1)


@pytest.mark.parametrize(
    "rule, message",
    [
        (P(freq="yearly"), "freq"),
        (P(interval=0), "interval"),
        (P(freq="weekly", weekdays=()), "weekdays"),
        (P(freq="weekly", weekdays=(0,)), "weekdays"),
        (P(freq="weekly", weekdays=(8,)), "weekdays"),
        (P(freq="monthly", month_day=None), "month_day"),
        (P(freq="monthly", month_day=32), "month_day"),
        (P(until=date(2026, 12, 1)), "until"),
    ],
)
def test_validate_rejects_bad_specs(rule, message):
    with pytest.raises(ValueError, match=message):
        validate(rule)


def test_validate_accepts_good_specs():
    validate(P())
    validate(P(freq="weekly", weekdays=(1, 7)))
    validate(P(freq="monthly", month_day=31, until=date(2026, 12, 2)))
