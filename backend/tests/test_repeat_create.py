"""Creating a repeating event or task materializes real occurrence rows."""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select

from app.models import Event, RepeatRule, RepeatSkip, Task
from app.services import repeat as repeat_service

TODAY = date.today()


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _at(day: date, hh: int, mm: int = 0) -> str:
    return datetime(day.year, day.month, day.day, hh, mm).isoformat()


async def _event(client, start: date, repeat: dict | None, **extra):
    body = {
        "title": "Standup", "start_at": _at(start, 9), "end_at": _at(start, 9, 30),
        "repeat": repeat, **extra,
    }
    return await client.post("/api/events", json=body)


async def _rows(session, model, rule_id):
    order = Event.start_at if model is Event else Task.planned_date
    return list(
        (await session.scalars(select(model).where(model.repeat_rule_id == rule_id).order_by(order))).all()
    )


async def test_create_event_with_weekly_repeat_materializes_8_weeks(client, session):
    start = TODAY
    resp = await _event(client, start, {"freq": "weekly"})
    assert resp.status_code == 201, resp.text
    first = resp.json()
    assert first["repeat_rule_id"] is not None
    assert first["repeat_index_date"] == start.isoformat()
    assert first["repeat_detached"] is False

    rows = await _rows(session, Event, first["repeat_rule_id"])
    # Weekly on the start's weekday, from start through today + 8 weeks (exclusive).
    expected = [start + timedelta(weeks=i) for i in range(8)]
    assert [r.repeat_index_date for r in rows] == expected
    assert all(r.start_at.time().hour == 9 and r.duration_minutes == 30 for r in rows)
    assert all(r.title == "Standup" for r in rows)

    rule = await session.get(RepeatRule, first["repeat_rule_id"])
    assert rule.kind == "event"
    assert rule.weekdays == [start.isoweekday()]
    assert rule.reminder_offsets == []


async def test_create_returns_first_matching_occurrence(client, session):
    # Starting on a day the pattern does not produce: the series starts on the
    # first day it does, and that is the row returned.
    start = _monday(TODAY) + timedelta(days=7)  # a Monday, in the future
    resp = await _event(client, start, {"freq": "weekly", "weekdays": [3, 5]})
    assert resp.status_code == 201, resp.text
    first = resp.json()
    wednesday = start + timedelta(days=2)
    assert first["start_at"] == _at(wednesday, 9)
    assert first["repeat_index_date"] == wednesday.isoformat()
    rule = await session.get(RepeatRule, first["repeat_rule_id"])
    assert rule.starts_on == wednesday
    rows = await _rows(session, Event, rule.id)
    assert rows[0].id == first["id"]
    assert {r.start_at.date().isoweekday() for r in rows} == {3, 5}
    # Nothing is left on the Monday that was asked for.
    count = await session.scalar(select(func.count()).select_from(Event).where(Event.user_id == rule.user_id))
    assert count == len(rows)


async def test_monthly_31st_series_skips_short_months(client, session):
    start = date(TODAY.year + 1, 1, 31)
    resp = await _event(client, start, {"freq": "monthly"})
    assert resp.status_code == 201, resp.text
    rule = await session.get(RepeatRule, resp.json()["repeat_rule_id"])
    assert rule.month_day == 31
    # Far beyond the horizon only the first occurrence exists until weeks get closer.
    rows = await _rows(session, Event, rule.id)
    assert [r.repeat_index_date for r in rows] == [start]
    await repeat_service.extend_rule(session, rule, date(TODAY.year + 1, 8, 1))
    await session.commit()
    rows = await _rows(session, Event, rule.id)
    assert [r.repeat_index_date.month for r in rows] == [1, 3, 5, 7]


async def test_create_task_with_repeat_requires_planned_date(client):
    resp = await client.post("/api/tasks", json={"name": "Water plants", "repeat": {"freq": "daily"}})
    assert resp.status_code == 422
    assert "planned date" in resp.text


async def test_create_task_series_each_occurrence_own_row(client, session):
    resp = await client.post(
        "/api/tasks",
        json={
            "name": "Water plants", "planned_date": TODAY.isoformat(),
            "repeat": {"freq": "daily", "interval": 2, "until": (TODAY + timedelta(days=6)).isoformat()},
        },
    )
    assert resp.status_code == 201, resp.text
    first = resp.json()
    rows = await _rows(session, Task, first["repeat_rule_id"])
    assert [r.planned_date for r in rows] == [TODAY + timedelta(days=d) for d in (0, 2, 4, 6)]
    assert [r.planned_time for r in rows] == [None] * 4
    assert len({r.id for r in rows}) == 4
    # Ticking one leaves the others alone.
    done = await client.patch(f"/api/tasks/{rows[1].id}", json={"status": "done"})
    assert done.status_code == 200
    await session.refresh(rows[2])
    assert rows[2].status == "todo"


async def test_template_copies_tags_notes_link_and_due_offset(client, session):
    tag = (await client.post("/api/tags", json={"name": "Health", "color": "#aabbcc"})).json()
    task = (await client.post("/api/tasks", json={"name": "Gym log"})).json()
    resp = await _event(
        client, TODAY, {"freq": "daily", "until": (TODAY + timedelta(days=2)).isoformat()},
        tag_ids=[tag["id"]], notes="bring water", task_id=task["id"],
    )
    rows = await _rows(session, Event, resp.json()["repeat_rule_id"])
    assert len(rows) == 3
    assert all(r.tag_ids == [tag["id"]] and r.notes == "bring water" and r.task_id == task["id"] for r in rows)

    resp = await client.post(
        "/api/tasks",
        json={
            "name": "Report", "planned_date": TODAY.isoformat(), "planned_time": "10:00:00",
            "est_minutes": 45, "priority": "high", "due_date": (TODAY + timedelta(days=3)).isoformat(),
            "repeat": {"freq": "weekly", "until": (TODAY + timedelta(weeks=2)).isoformat()},
        },
    )
    rows = await _rows(session, Task, resp.json()["repeat_rule_id"])
    assert [r.due_date - r.planned_date for r in rows] == [timedelta(days=3)] * 3
    assert all(r.priority == "high" and r.est_minutes == 45 and str(r.planned_time) == "10:00:00" for r in rows)


async def test_extend_is_idempotent_and_respects_skips(client, session):
    resp = await _event(client, TODAY, {"freq": "daily"})
    rule = await session.get(RepeatRule, resp.json()["repeat_rule_id"])
    before = len(await _rows(session, Event, rule.id))
    assert before == 56
    assert await repeat_service.extend_rule(session, rule, repeat_service.horizon(TODAY)) == 0

    session.add(RepeatSkip(repeat_rule_id=rule.id, index_date=TODAY + timedelta(days=60)))
    await session.flush()
    created = await repeat_service.extend_rule(session, rule, TODAY + timedelta(days=63))
    await session.commit()
    assert created == 6  # days 56..62, minus the skipped day 60
    dates = {r.repeat_index_date for r in await _rows(session, Event, rule.id)}
    assert TODAY + timedelta(days=60) not in dates
    assert TODAY + timedelta(days=62) in dates


async def test_routine_source_cannot_repeat(client):
    resp = await _event(client, TODAY, {"freq": "daily"}, source="routine")
    assert resp.status_code == 422


async def test_repeat_with_no_dates_is_422(client):
    # Monthly on the 31st, ending before any month with a 31st after the start.
    start = date(TODAY.year + 1, 4, 1)
    resp = await _event(
        client, start, {"freq": "monthly", "month_day": 31, "until": date(TODAY.year + 1, 4, 30).isoformat()}
    )
    assert resp.status_code == 422
    assert "no dates" in resp.text


async def test_bad_spec_is_422(client):
    resp = await _event(client, TODAY, {"freq": "weekly", "weekdays": [9]})
    assert resp.status_code == 422
    resp = await _event(client, TODAY, {"freq": "yearly"})
    assert resp.status_code == 422
    resp = await _event(client, TODAY, {"freq": "daily", "until": (TODAY - timedelta(days=1)).isoformat()})
    assert resp.status_code == 422


async def test_rejected_task_repeat_leaves_nothing_behind(client):
    bad = await client.post(
        "/api/tasks",
        json={"name": "Nope", "planned_date": TODAY.isoformat(), "repeat": {"freq": "weekly", "weekdays": [0]}},
    )
    assert bad.status_code == 422
    await client.post("/api/tasks", json={"name": "Fine"})
    names = [t["name"] for t in (await client.get("/api/tasks")).json()]
    assert names == ["Fine"]


async def test_plain_create_is_unchanged(client):
    resp = await _event(client, TODAY, None)
    assert resp.status_code == 201
    assert resp.json()["repeat_rule_id"] is None
    assert resp.json()["repeat_index_date"] is None
