"""Series are extended by the Sunday roll (for every user with a rule, routine or
not) and lazily when a week is opened; the week payload keeps a series' missed
occurrences on their own days."""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app.models import Event, RepeatRule, Task
from app.scheduler.jobs import roll_next_week
from app.services import calendar as calendar_service
from app.services import repeat as repeat_service

TODAY = date.today()


def _at(day: date, hh: int) -> str:
    return datetime(day.year, day.month, day.day, hh).isoformat()


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def _daily_event(client, start=TODAY):
    resp = await client.post(
        "/api/events",
        json={"title": "Walk", "start_at": _at(start, 7), "end_at": _at(start, 8), "repeat": {"freq": "daily"}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _last_index(session, model, rule_id) -> date:
    return await session.scalar(
        select(func.max(model.repeat_index_date)).where(model.repeat_rule_id == rule_id)
    )


async def test_roll_extends_series_for_user_without_routine(client, session):
    first = await _daily_event(client)
    rule_id = first["repeat_rule_id"]
    assert await _last_index(session, Event, rule_id) == TODAY + timedelta(days=55)

    later = TODAY + timedelta(days=14)
    result = await roll_next_week(session, later)
    assert result["skipped_reason"] == "no active routine"
    assert result["repeat_created"] == 14
    assert await _last_index(session, Event, rule_id) == later + timedelta(days=55)
    # Idempotent.
    assert (await roll_next_week(session, later))["repeat_created"] == 0


async def test_roll_keeps_routine_summary_shape(client, session):
    routine_id = (await client.post("/api/routines", json={"name": "Default"})).json()["id"]
    await client.post(
        f"/api/routines/{routine_id}/blocks",
        json={"days": [1], "start_time": "09:00:00", "end_time": "10:00:00", "task_name": "Plan", "tag_ids": []},
    )
    await _daily_event(client)
    result = await roll_next_week(session, TODAY + timedelta(days=7))
    assert result["created"] == 1
    assert len(result["users"]) == 1
    assert result["repeat_created"] == 7


async def test_opening_a_far_week_extends_through_it_capped(client, session):
    first = await _daily_event(client)
    rule_id = first["repeat_rule_id"]
    far = _monday(TODAY) + timedelta(weeks=20)
    resp = await client.get(f"/api/weeks/{far.isoformat()}")
    assert resp.status_code == 200
    assert len([e for e in resp.json()["events"] if e["repeat_rule_id"] == rule_id]) == 7
    assert await _last_index(session, Event, rule_id) == far + timedelta(days=6)

    beyond = _monday(TODAY) + timedelta(weeks=60)
    await client.get(f"/api/weeks/{beyond.isoformat()}")
    assert await _last_index(session, Event, rule_id) == TODAY + timedelta(days=repeat_service.LAZY_CAP_DAYS - 1)


async def test_opening_a_week_fills_a_series_left_behind(client, session):
    first = await _daily_event(client)
    rule = await session.get(RepeatRule, first["repeat_rule_id"])
    # As if the roll had not run for a while: drop the rows past two weeks out.
    rows = (await session.scalars(select(Event).where(Event.repeat_index_date >= TODAY + timedelta(days=14)))).all()
    for row in rows:
        await session.delete(row)
    await session.commit()
    await client.get(f"/api/weeks/{TODAY.isoformat()}")
    assert await _last_index(session, Event, rule.id) == TODAY + timedelta(days=55)


async def _daily_task(client, start):
    resp = await client.post(
        "/api/tasks", json={"name": "Meds", "planned_date": start.isoformat(), "repeat": {"freq": "daily"}}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_week_keeps_missed_occurrences_on_their_own_days(client, session):
    start = _monday(TODAY) - timedelta(weeks=2)
    await _daily_task(client, start)
    once = (await client.post("/api/tasks", json={"name": "Once", "planned_date": start.isoformat()})).json()
    payload = await calendar_service.get_week(session, start, 1, today=TODAY)
    names = sorted((t.name, t.planned_date) for t in payload["tasks"])
    # Every day of that past week keeps its missed occurrence; a one-off overdue task
    # is shown on today instead, never on its past day.
    assert names == [("Meds", start + timedelta(days=d)) for d in range(7)]
    assert all(t.id != once["id"] for t in payload["tasks"])


async def test_current_week_carries_every_missed_occurrence(client, session):
    start = TODAY - timedelta(days=20)
    await _daily_task(client, start)
    payload = await calendar_service.get_week(session, TODAY, 1, today=TODAY)
    missed = [t for t in payload["tasks"] if t.planned_date < TODAY]
    assert len(missed) == 20  # all of them, so the strip can count "missed N"
    in_week = [t for t in payload["tasks"] if t.planned_date >= _monday(TODAY)]
    assert len(in_week) == 7


async def test_task_series_extends_too(client, session):
    first = await _daily_task(client, TODAY)
    later = TODAY + timedelta(days=7)
    await roll_next_week(session, later)
    assert await _last_index(session, Task, first["repeat_rule_id"]) == later + timedelta(days=55)
