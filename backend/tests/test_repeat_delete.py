"""Deleting (events) and archiving (tasks) occurrences of a series, by scope."""

from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.models import Event, RepeatRule, RepeatSkip, Task
from app.services import repeat as repeat_service

TODAY = date.today()
START = TODAY - timedelta(days=7)


def _at(day: date, hh: int, mm: int = 0) -> str:
    return datetime(day.year, day.month, day.day, hh, mm).isoformat()


async def _event_series(client):
    resp = await client.post(
        "/api/events",
        json={
            "title": "Standup", "start_at": _at(START, 9), "end_at": _at(START, 9, 30),
            "repeat": {"freq": "daily"},
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _task_series(client):
    resp = await client.post(
        "/api/tasks",
        json={"name": "Water", "planned_date": START.isoformat(), "repeat": {"freq": "daily"}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _by_day(session, model, rule_id):
    session.expire_all()
    rows = (await session.scalars(select(model).where(model.repeat_rule_id == rule_id))).all()
    return {r.repeat_index_date: r for r in rows}


async def _skips(session, rule_id):
    rows = await session.scalars(select(RepeatSkip.index_date).where(RepeatSkip.repeat_rule_id == rule_id))
    return sorted(rows.all())


async def _extend(session, rule_id):
    rule = await session.get(RepeatRule, rule_id)
    created = await repeat_service.extend_rule(session, rule, repeat_service.horizon(TODAY))
    await session.commit()
    return created


async def test_delete_only_this_records_skip(client, session):
    first = await _event_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Event, rule_id)
    resp = await client.delete(f"/api/events/{rows[TODAY].id}")
    assert resp.status_code == 204
    assert await _skips(session, rule_id) == [TODAY]
    assert await _extend(session, rule_id) == 0
    assert TODAY not in await _by_day(session, Event, rule_id)


async def test_delete_detached_only_this_records_skip(client, session):
    first = await _event_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Event, rule_id)
    target = rows[TODAY + timedelta(days=1)]
    tomorrow2 = TODAY + timedelta(days=2)
    await client.patch(
        f"/api/events/{target.id}", json={"start_at": _at(tomorrow2, 18), "end_at": _at(tomorrow2, 19)}
    )
    await client.delete(f"/api/events/{target.id}")
    assert await _skips(session, rule_id) == [TODAY + timedelta(days=1)]
    assert await _extend(session, rule_id) == 0


async def test_delete_following_sets_until_and_keeps_past(client, session):
    first = await _event_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Event, rule_id)
    solo = rows[TODAY + timedelta(days=4)]
    await client.patch(f"/api/events/{solo.id}", json={"title": "Offsite"})
    resp = await client.delete(f"/api/events/{rows[TODAY].id}", params={"scope": "following"})
    assert resp.status_code == 204
    rule = await session.get(RepeatRule, rule_id)
    await session.refresh(rule)
    assert rule.until == TODAY - timedelta(days=1)
    left = await _by_day(session, Event, rule_id)
    assert sorted(left) == [START + timedelta(days=i) for i in range(7)] + [TODAY + timedelta(days=4)]
    assert left[TODAY + timedelta(days=4)].title == "Offsite"
    assert await _extend(session, rule_id) == 0


async def test_delete_following_a_detached_pivot_deletes_it(client, session):
    first = await _event_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Event, rule_id)
    pivot = rows[TODAY]
    await client.patch(f"/api/events/{pivot.id}", json={"title": "Mine"})
    await client.delete(f"/api/events/{pivot.id}", params={"scope": "following"})
    assert TODAY not in await _by_day(session, Event, rule_id)


async def test_delete_all_removes_rule_keeps_detached_unlinked(client, session):
    first = await _event_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Event, rule_id)
    solo_id = rows[START + timedelta(days=2)].id
    await client.patch(f"/api/events/{solo_id}", json={"title": "Kept"})
    await client.delete(f"/api/events/{rows[TODAY + timedelta(days=1)].id}")  # a skip too
    resp = await client.delete(f"/api/events/{rows[TODAY].id}", params={"scope": "all"})
    assert resp.status_code == 204
    session.expire_all()
    assert await session.get(RepeatRule, rule_id) is None
    assert await _skips(session, rule_id) == []
    events = (await session.scalars(select(Event))).all()
    assert [(e.id, e.title, e.repeat_rule_id, e.repeat_index_date) for e in events] == [
        (solo_id, "Kept", None, None)
    ]


async def test_archive_task_only_this_is_not_regenerated(client, session):
    first = await _task_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Task, rule_id)
    resp = await client.delete(f"/api/tasks/{rows[TODAY].id}")
    assert resp.status_code == 200
    assert resp.json()["status"] == "archived"
    assert await _skips(session, rule_id) == []
    assert await _extend(session, rule_id) == 0
    rows = await _by_day(session, Task, rule_id)
    assert rows[TODAY].status == "archived"
    assert rows[TODAY + timedelta(days=1)].status == "todo"


async def test_archive_task_following(client, session):
    first = await _task_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Task, rule_id)
    done = rows[START + timedelta(days=1)]
    await client.patch(f"/api/tasks/{done.id}", json={"status": "done"})
    solo = rows[TODAY + timedelta(days=3)]
    await client.patch(f"/api/tasks/{solo.id}", json={"name": "Mine"})
    resp = await client.delete(f"/api/tasks/{rows[TODAY].id}", params={"scope": "following"})
    assert resp.status_code == 200
    rule = await session.get(RepeatRule, rule_id)
    await session.refresh(rule)
    assert rule.until == TODAY - timedelta(days=1)
    rows = await _by_day(session, Task, rule_id)
    assert all(r.status == "archived" for d, r in rows.items() if d >= TODAY and d != TODAY + timedelta(days=3))
    assert rows[TODAY + timedelta(days=3)].status == "todo"
    assert rows[START + timedelta(days=1)].status == "done"
    assert rows[START].status == "todo"


async def test_archive_task_all_sets_until_today(client, session):
    first = await _task_series(client)
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Task, rule_id)
    solo = rows[START + timedelta(days=2)]
    await client.patch(f"/api/tasks/{solo.id}", json={"notes": "keep me"})
    resp = await client.delete(f"/api/tasks/{rows[TODAY].id}", params={"scope": "all"})
    assert resp.status_code == 200
    rule = await session.get(RepeatRule, rule_id)
    await session.refresh(rule)
    assert rule.until == TODAY
    rows = await _by_day(session, Task, rule_id)
    assert {d for d, r in rows.items() if r.status != "archived"} == {START + timedelta(days=2)}
    assert await _extend(session, rule_id) == 0


async def test_bad_delete_scope_is_422(client):
    first = await _event_series(client)
    resp = await client.delete(f"/api/events/{first['id']}", params={"scope": "nope"})
    assert resp.status_code == 422
