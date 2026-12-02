"""Editing an occurrence of a series with a scope: this / following / all."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from app.models import Event, RepeatRule, RepeatSkip, Task

TODAY = date.today()
START = TODAY - timedelta(days=7)


def _at(day: date, hh: int, mm: int = 0) -> str:
    return datetime(day.year, day.month, day.day, hh, mm).isoformat()


async def _series(client, start=START, **repeat):
    resp = await client.post(
        "/api/events",
        json={
            "title": "Standup", "start_at": _at(start, 9), "end_at": _at(start, 9, 30),
            "repeat": {"freq": "daily", **repeat},
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _rows(session, model, rule_id):
    session.expire_all()
    return list(
        (
            await session.scalars(
                select(model).where(model.repeat_rule_id == rule_id).order_by(model.repeat_index_date)
            )
        ).all()
    )


def _by_day(rows):
    return {r.repeat_index_date: r for r in rows}


async def _patch(client, kind, row_id, body, scope=None):
    params = {"scope": scope} if scope else None
    return await client.patch(f"/api/{kind}/{row_id}", json=body, params=params)


async def test_edit_only_this_detaches(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    target = rows[TODAY]
    resp = await _patch(client, "events", target.id, {"title": "Planning"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["repeat_detached"] is True
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    assert rows[TODAY].title == "Planning"
    assert rows[TODAY + timedelta(days=1)].title == "Standup"


async def test_complete_never_detaches_or_copies(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    resp = await client.post(f"/api/events/{rows[TODAY].id}/complete")
    assert resp.json()["repeat_detached"] is False
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    assert rows[TODAY].completed_at is not None
    assert rows[TODAY + timedelta(days=1)].completed_at is None


async def test_status_change_never_detaches_or_copies(client, session):
    task = (
        await client.post(
            "/api/tasks",
            json={"name": "Water", "planned_date": START.isoformat(), "repeat": {"freq": "daily"}},
        )
    ).json()
    rows = _by_day(await _rows(session, Task, task["repeat_rule_id"]))
    resp = await _patch(client, "tasks", rows[TODAY].id, {"status": "done"}, scope="all")
    assert resp.status_code == 200, resp.text
    assert resp.json()["repeat_detached"] is False
    rows = _by_day(await _rows(session, Task, task["repeat_rule_id"]))
    assert rows[TODAY].status == "done"
    assert all(r.status == "todo" for d, r in rows.items() if d != TODAY)


async def test_edit_all_changes_past_but_not_completion(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    past = rows[START + timedelta(days=1)]
    await client.post(f"/api/events/{past.id}/complete")

    resp = await _patch(
        client, "events", rows[TODAY].id, {"title": "Sync", "notes": "agenda"}, scope="all"
    )
    assert resp.status_code == 200, resp.text
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    assert all(r.title == "Sync" and r.notes == "agenda" for r in rows.values())
    assert rows[START + timedelta(days=1)].completed_at is not None
    assert rows[START + timedelta(days=2)].completed_at is None
    assert all(r.repeat_detached is False for r in rows.values())
    rule = await session.get(RepeatRule, first["repeat_rule_id"])
    assert rule.template["title"] == "Sync"


async def test_edit_all_time_change_keeps_each_index_date(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    target = rows[TODAY]
    resp = await _patch(
        client, "events", target.id,
        {"start_at": _at(TODAY, 14), "end_at": _at(TODAY, 15, 15)}, scope="all",
    )
    assert resp.status_code == 200, resp.text
    rows = await _rows(session, Event, first["repeat_rule_id"])
    for r in rows:
        assert r.start_at == datetime.combine(r.repeat_index_date, time(14))
        assert r.end_at == datetime.combine(r.repeat_index_date, time(15, 15))
    # New occurrences are generated at the new time too.
    rule = await session.get(RepeatRule, first["repeat_rule_id"])
    assert rule.template["start_time"] == "14:00:00"
    assert rule.template["minutes"] == 75


async def test_edit_all_skips_detached(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    solo = rows[TODAY + timedelta(days=2)]
    await _patch(client, "events", solo.id, {"title": "Offsite"})
    await _patch(client, "events", rows[TODAY].id, {"title": "Sync"}, scope="all")
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    assert rows[TODAY + timedelta(days=2)].title == "Offsite"
    assert rows[TODAY + timedelta(days=3)].title == "Sync"


async def test_edit_all_on_a_detached_row_updates_it_too(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    solo = rows[TODAY]
    await _patch(client, "events", solo.id, {"notes": "mine"})
    resp = await _patch(client, "events", solo.id, {"title": "Sync"}, scope="all")
    assert resp.json()["title"] == "Sync"
    assert resp.json()["notes"] == "mine"


async def test_edit_following_splits_the_rule(client, session):
    first = await _series(client)
    old_id = first["repeat_rule_id"]
    rows = _by_day(await _rows(session, Event, old_id))
    pivot = rows[TODAY]
    resp = await _patch(client, "events", pivot.id, {"title": "New standup"}, scope="following")
    assert resp.status_code == 200, resp.text
    new_id = resp.json()["repeat_rule_id"]
    assert new_id != old_id

    old = await session.get(RepeatRule, old_id)
    new = await session.get(RepeatRule, new_id)
    await session.refresh(old)
    assert old.until == TODAY - timedelta(days=1)
    assert new.starts_on == TODAY
    assert new.template["title"] == "New standup"
    assert old.template["title"] == "Standup"

    before = await _rows(session, Event, old_id)
    assert {r.repeat_index_date for r in before} == {START + timedelta(days=i) for i in range(7)}
    assert all(r.title == "Standup" for r in before)
    after = await _rows(session, Event, new_id)
    assert min(r.repeat_index_date for r in after) == TODAY
    assert all(r.title == "New standup" for r in after)


async def test_edit_following_moves_detached_and_skips_to_new_rule(client, session):
    first = await _series(client)
    old_id = first["repeat_rule_id"]
    rows = _by_day(await _rows(session, Event, old_id))
    solo = rows[TODAY + timedelta(days=3)]
    await _patch(client, "events", solo.id, {"title": "Offsite"})
    gone = rows[TODAY + timedelta(days=5)]
    await client.delete(f"/api/events/{gone.id}")

    resp = await _patch(client, "events", rows[TODAY].id, {"title": "New"}, scope="following")
    new_id = resp.json()["repeat_rule_id"]
    after = _by_day(await _rows(session, Event, new_id))
    assert after[TODAY + timedelta(days=3)].title == "Offsite"
    assert after[TODAY + timedelta(days=3)].repeat_detached is True
    assert TODAY + timedelta(days=5) not in after
    skips = (await session.scalars(select(RepeatSkip).where(RepeatSkip.repeat_rule_id == new_id))).all()
    assert [s.index_date for s in skips] == [TODAY + timedelta(days=5)]


async def test_edit_following_at_first_occurrence_is_all(client, session):
    first = await _series(client, start=TODAY)
    resp = await _patch(client, "events", first["id"], {"title": "All of it"}, scope="following")
    assert resp.json()["repeat_rule_id"] == first["repeat_rule_id"]
    rows = await _rows(session, Event, first["repeat_rule_id"])
    assert all(r.title == "All of it" for r in rows)


async def test_date_change_needs_scope_this(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    tomorrow = TODAY + timedelta(days=1)
    target = rows[TODAY]
    bad = await _patch(
        client, "events", target.id, {"start_at": _at(tomorrow, 9), "end_at": _at(tomorrow, 10)}, scope="all"
    )
    assert bad.status_code == 422
    ok = await _patch(
        client, "events", target.id, {"start_at": _at(tomorrow, 11), "end_at": _at(tomorrow, 12)}
    )
    assert ok.status_code == 200
    assert ok.json()["repeat_detached"] is True
    assert ok.json()["repeat_index_date"] == TODAY.isoformat()


async def test_move_detaches(client, session):
    first = await _series(client)
    rows = _by_day(await _rows(session, Event, first["repeat_rule_id"]))
    resp = await client.post(f"/api/events/{rows[TODAY].id}/move", json={"start_at": _at(TODAY, 16)})
    assert resp.json()["repeat_detached"] is True


async def test_bad_scope_is_422(client, session):
    first = await _series(client)
    resp = await _patch(client, "events", first["id"], {"title": "x"}, scope="everything")
    assert resp.status_code == 422


async def test_task_edit_all_copies_name_priority_and_due_offset(client, session):
    task = (
        await client.post(
            "/api/tasks",
            json={
                "name": "Report", "planned_date": START.isoformat(), "planned_time": "09:00:00",
                "repeat": {"freq": "weekly"},
            },
        )
    ).json()
    rows = _by_day(await _rows(session, Task, task["repeat_rule_id"]))
    done = rows[START]
    await _patch(client, "tasks", done.id, {"status": "done"})
    target = rows[START + timedelta(weeks=1)]
    resp = await _patch(
        client, "tasks", target.id,
        {
            "name": "Weekly report", "priority": "high", "planned_time": "16:30:00", "est_minutes": 50,
            "due_date": (target.planned_date + timedelta(days=2)).isoformat(),
        },
        scope="all",
    )
    assert resp.status_code == 200, resp.text
    rows = await _rows(session, Task, task["repeat_rule_id"])
    for r in rows:
        assert (r.name, r.priority, r.est_minutes) == ("Weekly report", "high", 50)
        assert r.planned_time == time(16, 30)
        assert r.planned_date == r.repeat_index_date
        assert r.due_date == r.planned_date + timedelta(days=2)
    assert _by_day(rows)[START].status == "done"


async def test_task_planned_date_change_needs_scope_this(client, session):
    task = (
        await client.post(
            "/api/tasks",
            json={"name": "Water", "planned_date": TODAY.isoformat(), "repeat": {"freq": "daily"}},
        )
    ).json()
    bad = await _patch(
        client, "tasks", task["id"], {"planned_date": (TODAY + timedelta(days=1)).isoformat()}, scope="following"
    )
    assert bad.status_code == 422
    ok = await _patch(client, "tasks", task["id"], {"planned_date": (TODAY + timedelta(days=1)).isoformat()})
    assert ok.json()["repeat_detached"] is True


async def test_re_plan_detaches(client, session):
    task = (
        await client.post(
            "/api/tasks",
            json={"name": "Water", "planned_date": (TODAY - timedelta(days=2)).isoformat(), "repeat": {"freq": "daily"}},
        )
    ).json()
    resp = await client.post("/api/tasks/re-plan", json={"task_ids": [task["id"]], "to_date": TODAY.isoformat()})
    assert resp.json()[0]["repeat_detached"] is True


async def test_scope_on_non_series_row_is_plain_edit(client, session):
    event = (
        await client.post(
            "/api/events", json={"title": "Dentist", "start_at": _at(TODAY, 9), "end_at": _at(TODAY, 10)}
        )
    ).json()
    resp = await _patch(client, "events", event["id"], {"title": "Dentist!"}, scope="all")
    assert resp.status_code == 200
    assert resp.json()["repeat_detached"] is False
    task = (await client.post("/api/tasks", json={"name": "Alone"})).json()
    resp = await _patch(client, "tasks", task["id"], {"name": "Still alone"}, scope="following")
    assert resp.status_code == 200
    assert resp.json()["repeat_detached"] is False
