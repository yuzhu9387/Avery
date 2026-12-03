"""Changing a series' rule (PUT /{events|tasks}/{id}/repeat) and listing a series'
other occurrences (GET /{events|tasks}/{id}/series)."""

from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.models import Event, RepeatRule, Task

TODAY = date.today()
MONDAY = TODAY - timedelta(days=TODAY.weekday())
START = MONDAY - timedelta(weeks=2)  # a Monday two weeks back


def _at(day: date, hh: int, mm: int = 0) -> str:
    return datetime(day.year, day.month, day.day, hh, mm).isoformat()


async def _weekly_event(client, weekdays=(1, 3)):
    resp = await client.post(
        "/api/events",
        json={
            "title": "Gym", "start_at": _at(START, 7), "end_at": _at(START, 8),
            "repeat": {"freq": "weekly", "weekdays": list(weekdays)},
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _by_day(session, model, rule_id):
    session.expire_all()
    rows = (await session.scalars(select(model).where(model.repeat_rule_id == rule_id))).all()
    return {r.repeat_index_date: r for r in rows}


async def _put(client, kind, row_id, repeat):
    return await client.put(f"/api/{kind}/{row_id}/repeat", json={"repeat": repeat})


async def _series_by_day(session, model, name_field, name):
    """Every occurrence of the series across the rule split a change makes (past on
    the old rule, today on on the new one), keyed by index date."""
    session.expire_all()
    rows = (await session.scalars(
        select(model).where(getattr(model, name_field) == name, model.repeat_index_date.is_not(None))
    )).all()
    return {r.repeat_index_date: r for r in rows}


NEXT_MONDAY = MONDAY + timedelta(weeks=1)


async def test_rule_change_applies_from_today_and_leaves_the_past(client, session):
    """User ruling: changing the rule rewrites nothing before today — past
    occurrences keep their days, completion and notes; no past dates are added."""
    first = await _weekly_event(client)  # Mon + Wed since two weeks back
    rows = await _by_day(session, Event, first["repeat_rule_id"])
    done_id = rows[START].id
    await client.post(f"/api/events/{done_id}/complete")
    past_wednesday = START + timedelta(days=2)

    resp = await _put(client, "events", first["id"], {"freq": "weekly", "weekdays": [1, 5]})
    assert resp.status_code == 200, resp.text
    assert resp.json()["rule"]["weekdays"] == [1, 5]

    rows = await _series_by_day(session, Event, "title", "Gym")
    past = {d: r for d, r in rows.items() if d < TODAY}
    future = {d: r for d, r in rows.items() if d >= TODAY}
    assert rows[START].id == done_id and rows[START].completed_at is not None
    assert past_wednesday in past  # a past Wednesday survives the switch to Mon/Fri
    assert not any(d.isoweekday() == 5 for d in past)  # no past Fridays generated
    assert {d.isoweekday() for d in future} == {1, 5}


async def test_rule_change_keeps_detached(client, session):
    first = await _weekly_event(client)
    rows = await _by_day(session, Event, first["repeat_rule_id"])
    wed_id = rows[NEXT_MONDAY + timedelta(days=2)].id
    await client.patch(f"/api/events/{wed_id}", json={"title": "Gym with Sam"})
    await _put(client, "events", first["id"], {"freq": "weekly", "weekdays": [1]})
    session.expire_all()
    kept = await session.get(Event, wed_id)
    assert kept.title == "Gym with Sam"
    rows = await _series_by_day(session, Event, "title", "Gym")
    assert {d.isoweekday() for d, r in rows.items() if d >= TODAY and not r.repeat_detached} == {1}


async def test_rule_change_from_a_past_occurrence_points_at_the_next_one(client, session):
    first = await _weekly_event(client)
    resp = await _put(client, "events", first["id"], {"freq": "weekly", "weekdays": [1]})
    body = resp.json()
    shown = await session.get(Event, body["item_id"])
    assert shown.repeat_index_date >= TODAY
    assert shown.repeat_index_date.isoweekday() == 1


async def test_rule_change_deleting_the_viewed_row_points_at_the_nearest(client, session):
    first = await _weekly_event(client)
    rows = await _by_day(session, Event, first["repeat_rule_id"])
    wed = rows[NEXT_MONDAY + timedelta(days=2)]
    resp = await _put(client, "events", wed.id, {"freq": "weekly", "weekdays": [1]})
    body = resp.json()
    assert body["item_id"] != wed.id
    nearest = await session.get(Event, body["item_id"])
    assert nearest.repeat_index_date == NEXT_MONDAY + timedelta(weeks=1)


async def test_until_change_trims_and_extends(client, session):
    first = await _weekly_event(client, weekdays=(1,))
    until = MONDAY + timedelta(weeks=2)
    await _put(client, "events", first["id"], {"freq": "weekly", "weekdays": [1], "until": until.isoformat()})
    assert max(await _series_by_day(session, Event, "title", "Gym")) == until
    await _put(client, "events", first["id"], {"freq": "weekly", "weekdays": [1]})
    assert max(await _series_by_day(session, Event, "title", "Gym")) > until


async def test_task_rule_change_keeps_past_and_archives_future_non_matching(client, session):
    task = (
        await client.post(
            "/api/tasks",
            json={"name": "Stretch", "planned_date": START.isoformat(), "repeat": {"freq": "daily"}},
        )
    ).json()
    rows = await _by_day(session, Task, task["repeat_rule_id"])
    past_tuesday_id = rows[START + timedelta(days=1)].id
    future_tuesday_id = rows[NEXT_MONDAY + timedelta(days=1)].id
    await client.patch(f"/api/tasks/{past_tuesday_id}", json={"status": "done"})
    resp = await _put(client, "tasks", task["id"], {"freq": "weekly", "weekdays": [1, 3]})
    assert resp.status_code == 200, resp.text
    session.expire_all()
    past = await session.get(Task, past_tuesday_id)
    assert (past.status, past.repeat_rule_id is not None) == ("done", True)
    gone = await session.get(Task, future_tuesday_id)
    assert (gone.status, gone.repeat_rule_id) == ("archived", None)
    rows = await _series_by_day(session, Task, "name", "Stretch")
    assert {d.isoweekday() for d, r in rows.items() if d >= TODAY} == {1, 3}


async def test_set_repeat_on_plain_event_starts_series_here(client, session):
    event = (
        await client.post(
            "/api/events", json={"title": "Piano", "start_at": _at(TODAY, 17), "end_at": _at(TODAY, 18)}
        )
    ).json()
    resp = await _put(client, "events", event["id"], {"freq": "daily", "interval": 7})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["item_id"] == event["id"]
    assert body["rule"]["starts_on"] == TODAY.isoformat()
    rows = await _by_day(session, Event, body["rule"]["id"])
    assert rows[TODAY].id == event["id"]
    assert len(rows) == 8


async def test_set_repeat_on_plain_task_needs_planned_date(client):
    task = (await client.post("/api/tasks", json={"name": "Someday"})).json()
    resp = await _put(client, "tasks", task["id"], {"freq": "daily"})
    assert resp.status_code == 422


async def test_set_repeat_on_routine_event_is_422(client):
    event = (
        await client.post(
            "/api/events",
            json={"title": "Deep work", "start_at": _at(TODAY, 9), "end_at": _at(TODAY, 11), "source": "routine"},
        )
    ).json()
    resp = await _put(client, "events", event["id"], {"freq": "daily"})
    assert resp.status_code == 422


async def test_set_repeat_null_stops_from_here(client, session):
    first = await _weekly_event(client, weekdays=(1,))
    rule_id = first["repeat_rule_id"]
    rows = await _by_day(session, Event, rule_id)
    here_id = rows[MONDAY].id
    resp = await _put(client, "events", here_id, None)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"rule": None, "item_id": here_id}
    session.expire_all()
    here = await session.get(Event, here_id)
    assert here.repeat_rule_id is None
    rule = await session.get(RepeatRule, rule_id)
    assert rule.until == MONDAY - timedelta(days=1)
    left = await _by_day(session, Event, rule_id)
    assert sorted(left) == [START, START + timedelta(weeks=1)]


async def test_set_repeat_null_on_first_occurrence_removes_the_rule(client, session):
    first = await _weekly_event(client, weekdays=(1,))
    rule_id = first["repeat_rule_id"]
    await _put(client, "events", first["id"], None)
    session.expire_all()
    assert await session.get(RepeatRule, rule_id) is None
    assert (await session.get(Event, first["id"])).repeat_rule_id is None


async def test_series_lists_upcoming_and_past(client, session):
    task = (
        await client.post(
            "/api/tasks",
            json={"name": "Read", "planned_date": (TODAY - timedelta(days=12)).isoformat(), "repeat": {"freq": "daily"}},
        )
    ).json()
    rows = await _by_day(session, Task, task["repeat_rule_id"])
    me = rows[TODAY]
    done = rows[TODAY - timedelta(days=1)]
    await client.patch(f"/api/tasks/{done.id}", json={"status": "done"})
    await client.delete(f"/api/tasks/{rows[TODAY + timedelta(days=1)].id}")  # archived: hidden

    resp = await client.get(f"/api/tasks/{me.id}/series")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["rule"]["freq"] == "daily"
    upcoming = [t["planned_date"] for t in body["upcoming"]]
    assert upcoming == [(TODAY + timedelta(days=d)).isoformat() for d in range(2, 12)]
    past = body["past"]
    assert [t["planned_date"] for t in past] == [(TODAY - timedelta(days=d)).isoformat() for d in range(1, 11)]
    assert past[0]["status"] == "done"
    assert past[1]["status"] == "todo"

    events = await client.get(f"/api/events/{(await _weekly_event(client))['id']}/series")
    assert events.status_code == 200
    assert len(events.json()["upcoming"]) == 10


async def test_series_of_plain_task_is_empty(client):
    task = (await client.post("/api/tasks", json={"name": "Once"})).json()
    resp = await client.get(f"/api/tasks/{task['id']}/series")
    assert resp.json() == {"rule": None, "upcoming": [], "past": []}
