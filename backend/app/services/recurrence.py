"""Which dates a repeat rule produces. Pure: naive dates in, naive dates out.

The frontend mirrors this in `frontend/src/lib/recurrence.ts`; keep the two in
step. Spec: docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md
("Repeat", patterns first version).

- daily: every `interval` days, counted from `starts_on`.
- weekly: on the ISO `weekdays` (1 = Monday .. 7 = Sunday), every `interval`
  weeks; weeks are counted from the Monday of the week holding `starts_on`.
- monthly: on `month_day`, every `interval` months counted from the month of
  `starts_on`. A month without that day (the 31st in April) is skipped, never
  moved to the last day.
- Nothing before `starts_on`; nothing after `until` (inclusive) when set.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

FREQS = ("daily", "weekly", "monthly")


@dataclass(frozen=True)
class Pattern:
    freq: str
    interval: int
    weekdays: tuple[int, ...]
    month_day: int | None
    starts_on: date
    until: date | None


def validate(p: Pattern) -> None:
    """Raise ValueError naming the first bad field."""
    if p.freq not in FREQS:
        raise ValueError(f"freq must be one of {', '.join(FREQS)}")
    if p.interval < 1:
        raise ValueError("interval must be at least 1")
    if p.freq == "weekly":
        if not p.weekdays or any(d < 1 or d > 7 for d in p.weekdays):
            raise ValueError("weekdays must be a non-empty list of 1 (Mon) .. 7 (Sun)")
    if p.freq == "monthly":
        if p.month_day is None or not 1 <= p.month_day <= 31:
            raise ValueError("month_day must be 1 .. 31")
    if p.until is not None and p.until < p.starts_on:
        raise ValueError("until must not be before the series start")


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _month_index(day: date) -> int:
    return day.year * 12 + day.month - 1


def matches(p: Pattern, day: date) -> bool:
    if day < p.starts_on or (p.until is not None and day > p.until):
        return False
    if p.freq == "daily":
        return (day - p.starts_on).days % p.interval == 0
    if p.freq == "weekly":
        weeks = (_monday(day) - _monday(p.starts_on)).days // 7
        return weeks % p.interval == 0 and day.isoweekday() in p.weekdays
    if p.freq == "monthly":
        months = _month_index(day) - _month_index(p.starts_on)
        return months % p.interval == 0 and day.day == p.month_day
    return False


def dates_between(p: Pattern, start: date, end_exclusive: date) -> list[date]:
    """Every date the pattern produces in [start, end_exclusive), ascending."""
    lo = max(start, p.starts_on)
    hi = end_exclusive
    if p.until is not None:
        hi = min(hi, p.until + timedelta(days=1))
    if lo >= hi:
        return []

    if p.freq == "daily":
        offset = (lo - p.starts_on).days
        first = p.starts_on + timedelta(days=-(-offset // p.interval) * p.interval)
        out = []
        day = first
        while day < hi:
            out.append(day)
            day += timedelta(days=p.interval)
        return out

    if p.freq == "weekly":
        out = []
        week = _monday(lo)
        anchor = _monday(p.starts_on)
        while week < hi:
            if ((week - anchor).days // 7) % p.interval == 0:
                for iso in sorted(set(p.weekdays)):
                    day = week + timedelta(days=iso - 1)
                    if lo <= day < hi:
                        out.append(day)
            week += timedelta(days=7)
        return out

    if p.freq == "monthly":
        out = []
        index = _month_index(lo)
        anchor = _month_index(p.starts_on)
        while True:
            year, month = divmod(index, 12)
            month += 1
            if date(year, month, 1) >= hi:
                break
            if (index - anchor) % p.interval == 0 and p.month_day is not None:
                if p.month_day <= calendar.monthrange(year, month)[1]:
                    day = date(year, month, p.month_day)
                    if lo <= day < hi:
                        out.append(day)
            index += 1
        return out

    return []
