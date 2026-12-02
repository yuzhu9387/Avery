"""Reminders x repeat: series default reminders, and offset reminders that follow a
series re-time. (Phase 2 and Phase 3 met at integration.)"""

from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.models import Event, Reminder, Task
from app.services import repeat as repeat_service

TODAY = date.today()
TOMORROW = TODAY + timedelta(days=1)


def _at(day: date, hh: int, mm: int = 0) -> str:
    return datetime(day.year, day.month, day.day, hh, mm).isoformat()


async def _event_series(client, start=TOMORROW):
    resp = await client.post("/api/events", json={
        "title": "Standup", "start_at": _at(start, 9), "end_at": _at(start, 9, 30),
        "repeat": {"freq": "daily"},
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _task_series(client, start=TOMORROW):
    resp = await client.post("/api/tasks", json={
        "name": "Water plants", "planned_date": start.isoformat(), "planned_time": "08:00:00",
        "repeat": {"freq": "daily"},
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _rows(session, model, rule_id):
    session.expire_all()
    return list((await session.scalars(
        select(model).where(model.repeat_rule_id == rule_id).order_by(model.repeat_index_date)
    )).all())


async def _reminders(session, column, ids):
    session.expire_all()
    return list((await session.scalars(select(Reminder).where(column.in_(ids)))).all())


async def test_series_offset_reaches_every_upcoming_occurrence_and_new_ones(client, session):
    first = await _event_series(client)
    resp = await client.post(
        f"/api/events/{first['id']}/series-reminders",
        json={"offset_minutes": 15, "action": "add", "scope": "all"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["reminder_offsets"] == [15]
    rows = [(r.id, r.start_at) for r in await _rows(session, Event, first["repeat_rule_id"])]
    rems = await _reminders(session, Reminder.event_id, [i for i, _ in rows])
    by_event = {r.event_id: (r.offset_minutes, r.remind_at) for r in rems}
    assert set(by_event) == {i for i, _ in rows}
    for row_id, start in rows:
        assert by_event[row_id] == (15, start - timedelta(minutes=15))

    # Occurrences generated later carry the series default too.
    rule = await repeat_service.get_rule(session, first["repeat_rule_id"])
    added = await repeat_service.extend_rule(session, rule, TODAY + timedelta(days=120))
    await session.commit()
    assert added > 0
    ids = [r.id for r in await _rows(session, Event, first["repeat_rule_id"])]
    rems = await _reminders(session, Reminder.event_id, ids)
    assert {r.event_id for r in rems} == set(ids)


async def test_removing_a_series_offset_drops_unsent_ones(client, session):
    first = await _task_series(client)
    for action in ("add", "remove"):
        resp = await client.post(
            f"/api/tasks/{first['id']}/series-reminders",
            json={"offset_minutes": 30, "action": action, "scope": "all"},
        )
        assert resp.status_code == 200, resp.text
    assert resp.json()["reminder_offsets"] == []
    rows = await _rows(session, Task, first["repeat_rule_id"])
    assert await _reminders(session, Reminder.task_id, [r.id for r in rows]) == []


async def test_following_scope_leaves_earlier_occurrences_alone(client, session):
    first = await _event_series(client)
    rows = await _rows(session, Event, first["repeat_rule_id"])
    first_id, third_id = rows[0].id, rows[2].id
    resp = await client.post(
        f"/api/events/{third_id}/series-reminders",
        json={"offset_minutes": 10, "action": "add", "scope": "following"},
    )
    assert resp.status_code == 200, resp.text
    rows = await _rows(session, Event, resp.json()["rule_id"])
    rems = await _reminders(session, Reminder.event_id, [r.id for r in rows])
    reminded = {r.event_id for r in rems}
    assert first_id not in reminded and third_id in reminded


async def test_not_on_a_non_repeating_item(client):
    event = (await client.post("/api/events", json={
        "title": "One-off", "start_at": _at(TOMORROW, 9), "end_at": _at(TOMORROW, 10),
    })).json()
    resp = await client.post(
        f"/api/events/{event['id']}/series-reminders",
        json={"offset_minutes": 10, "action": "add", "scope": "all"},
    )
    assert resp.status_code == 422


async def test_series_retime_moves_offset_reminders(client, session):
    first = await _event_series(client)
    rows = await _rows(session, Event, first["repeat_rule_id"])
    second_id, second_day = rows[1].id, rows[1].repeat_index_date
    created = await client.post("/api/reminders", json={"event_id": second_id, "offset_minutes": 15})
    assert created.status_code == 201, created.text
    resp = await client.patch(
        f"/api/events/{first['id']}", params={"scope": "all"},
        json={"start_at": _at(TOMORROW, 11), "end_at": _at(TOMORROW, 11, 30)},
    )
    assert resp.status_code == 200, resp.text
    rem = (await _reminders(session, Reminder.event_id, [second_id]))[0]
    assert rem.remind_at == datetime.combine(second_day, datetime.min.time()).replace(hour=10, minute=45)


async def test_task_series_retime_moves_offset_reminders(client, session):
    first = await _task_series(client)
    rows = await _rows(session, Task, first["repeat_rule_id"])
    second_id, second_day = rows[1].id, rows[1].repeat_index_date
    created = await client.post("/api/reminders", json={"task_id": second_id, "offset_minutes": 30})
    assert created.status_code == 201, created.text
    resp = await client.patch(
        f"/api/tasks/{first['id']}", params={"scope": "all"}, json={"planned_time": "10:00:00"},
    )
    assert resp.status_code == 200, resp.text
    rem = (await _reminders(session, Reminder.task_id, [second_id]))[0]
    assert rem.remind_at == datetime.combine(second_day, datetime.min.time()).replace(hour=9, minute=30)


async def test_starting_a_repeat_that_moves_the_item_moves_its_reminders(client, session):
    """Review finding 3: repeating an event weekly on another weekday moves it to the
    first day the pattern produces — its offset reminder must move with it."""
    day = TODAY + timedelta(days=7)
    event = (await client.post("/api/events", json={
        "title": "Review", "start_at": _at(day, 10), "end_at": _at(day, 11),
    })).json()
    created = await client.post("/api/reminders", json={"event_id": event["id"], "offset_minutes": 15})
    assert created.status_code == 201, created.text
    other = day.isoweekday() % 7 + 1  # the next weekday after the event's own
    resp = await client.put(f"/api/events/{event['id']}/repeat", json={"repeat": {"freq": "weekly", "weekdays": [other]}})
    assert resp.status_code == 200, resp.text
    moved = (await client.get(f"/api/events/{event['id']}")).json()
    assert moved["start_at"] != event["start_at"]
    rem = (await client.get("/api/reminders", params={"event_id": event["id"]})).json()[0]
    assert rem["remind_at"] == (datetime.fromisoformat(moved["start_at"]) - timedelta(minutes=15)).isoformat()


async def test_starting_a_repeat_that_moves_a_task_moves_its_reminders(client, session):
    day = TODAY + timedelta(days=7)
    task = (await client.post("/api/tasks", json={
        "name": "Report", "planned_date": day.isoformat(), "planned_time": "10:00:00",
    })).json()
    created = await client.post("/api/reminders", json={"task_id": task["id"], "offset_minutes": 30})
    assert created.status_code == 201, created.text
    other = day.isoweekday() % 7 + 1
    resp = await client.put(f"/api/tasks/{task['id']}/repeat", json={"repeat": {"freq": "weekly", "weekdays": [other]}})
    assert resp.status_code == 200, resp.text
    moved = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert moved["planned_date"] != task["planned_date"]
    rem = (await client.get("/api/reminders", params={"task_id": task["id"]})).json()[0]
    assert rem["remind_at"] == f"{moved['planned_date']}T09:30:00"
