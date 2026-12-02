"""Reminders target an event or a task; offset reminders follow their target.

See docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md,
"Reminders and the notification dropdown".
"""

from datetime import datetime

from app.models import Reminder
from app.services import reminders as service

NOW = datetime(2026, 12, 10, 12, 0)


async def _event(client, start="2026-12-03T10:00:00", end="2026-12-03T11:00:00", **body):
    resp = await client.post(
        "/api/events", json={"title": "Meet", "start_at": start, "end_at": end, **body}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _task(client, **body):
    resp = await client.post("/api/tasks", json={"name": "Form", **body})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _remind(client, **body):
    return await client.post("/api/reminders", json=body)


async def _reminder(client, rid):
    return (await client.get(f"/api/reminders/{rid}")).json()


# -- creating -----------------------------------------------------------------


async def test_create_event_reminder_with_offset_computes_remind_at(client):
    event_id = await _event(client)
    resp = await _remind(client, event_id=event_id, offset_minutes=15)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["event_id"] == event_id
    assert body["task_id"] is None
    assert body["offset_minutes"] == 15
    assert body["remind_at"] == "2026-12-03T09:45:00"
    assert body["read_at"] is None


async def test_create_task_offset_uses_planned_time_or_nine(client):
    timed = await _task(client, planned_date="2026-12-04", planned_time="14:30:00")
    untimed = await _task(client, name="Call", planned_date="2026-12-05")
    a = (await _remind(client, task_id=timed, offset_minutes=30)).json()
    b = (await _remind(client, task_id=untimed, offset_minutes=0)).json()
    assert a["remind_at"] == "2026-12-04T14:00:00"
    assert b["remind_at"] == "2026-12-05T09:00:00"


async def test_task_offset_without_planned_date_is_422(client):
    loose = await _task(client)
    resp = await _remind(client, task_id=loose, offset_minutes=15)
    assert resp.status_code == 422
    assert "planned date" in resp.json()["detail"]
    # An absolute reminder needs no start.
    ok = await _remind(client, task_id=loose, remind_at="2026-12-05T09:00:00")
    assert ok.status_code == 201


async def test_exactly_one_target_is_enforced(client):
    event_id = await _event(client)
    task_id = await _task(client)
    both = await _remind(client, task_id=task_id, event_id=event_id, remind_at="2026-12-05T09:00:00")
    neither = await _remind(client, remind_at="2026-12-05T09:00:00")
    assert both.status_code == 422
    assert neither.status_code == 422


async def test_exactly_one_of_remind_at_and_offset(client):
    event_id = await _event(client)
    both = await _remind(client, event_id=event_id, offset_minutes=5, remind_at="2026-12-05T09:00:00")
    neither = await _remind(client, event_id=event_id)
    negative = await _remind(client, event_id=event_id, offset_minutes=-5)
    assert both.status_code == 422
    assert neither.status_code == 422
    assert negative.status_code == 422


async def test_routine_and_synced_events_reject_reminders(client):
    for source in ("routine", "google", "lark"):
        event_id = await _event(client, source=source)
        resp = await _remind(client, event_id=event_id, offset_minutes=15)
        assert resp.status_code == 422, source
    agent = await _event(client, source="agent")
    assert (await _remind(client, event_id=agent, offset_minutes=15)).status_code == 201


async def test_another_users_event_is_404(client, make_client):
    event_id = await _event(client)
    other = make_client()
    await other.post(
        "/api/auth/signup",
        json={"email": "b@example.com", "password": "password123", "name": "B"},
    )
    resp = await other.post("/api/reminders", json={"event_id": event_id, "offset_minutes": 5})
    assert resp.status_code == 404


# -- firing -------------------------------------------------------------------


async def test_event_reminders_are_due_and_listed(client, session):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]

    due = await service.list_due(session, NOW)
    assert [r.id for r in due] == [rid]
    listed = (await client.get("/api/reminders")).json()
    assert [r["id"] for r in listed] == [rid]
    by_event = (await client.get("/api/reminders", params={"event_id": event_id})).json()
    assert [r["id"] for r in by_event] == [rid]


async def test_done_task_reminder_fires_archived_does_not(client, session):
    done = await _task(client, status="done")
    archived = await _task(client, name="Old")
    keep = (await _remind(client, task_id=done, remind_at="2026-12-05T09:00:00")).json()["id"]
    await _remind(client, task_id=archived, remind_at="2026-12-05T09:00:00")
    assert (await client.delete(f"/api/tasks/{archived}")).status_code == 200

    assert [r.id for r in await service.list_due(session, NOW)] == [keep]


async def test_deleting_event_cascades_its_reminders(client, session):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]
    assert (await client.delete(f"/api/events/{event_id}")).status_code == 204
    session.expire_all()
    assert await session.get(Reminder, rid) is None


async def test_mark_sent_twice_reports_once(client, session):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]
    assert await service.mark_sent(session, rid, NOW) is not None
    # A second, overlapping sweep that had already selected the row hands it out
    # again only if the update is unconditional.
    assert await service.mark_sent(session, rid, NOW) is None


# -- following the target -----------------------------------------------------


async def test_offset_reminder_follows_event_update_and_move(client):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]

    await client.patch(
        f"/api/events/{event_id}",
        json={"start_at": "2026-12-03T14:00:00", "end_at": "2026-12-03T15:00:00"},
    )
    assert (await _reminder(client, rid))["remind_at"] == "2026-12-03T13:45:00"

    moved = await client.post(f"/api/events/{event_id}/move", json={"start_at": "2026-12-04T08:00:00"})
    assert moved.status_code == 200
    assert (await _reminder(client, rid))["remind_at"] == "2026-12-04T07:45:00"


async def test_offset_reminder_follows_task_plan_and_re_plan(client):
    task_id = await _task(client, planned_date="2026-12-04", planned_time="14:00:00")
    rid = (await _remind(client, task_id=task_id, offset_minutes=60)).json()["id"]

    await client.patch(f"/api/tasks/{task_id}", json={"planned_time": "16:00:00"})
    assert (await _reminder(client, rid))["remind_at"] == "2026-12-04T15:00:00"

    await client.patch(f"/api/tasks/{task_id}", json={"planned_time": None})
    assert (await _reminder(client, rid))["remind_at"] == "2026-12-04T08:00:00"

    resp = await client.post("/api/tasks/re-plan", json={"task_ids": [task_id], "to_date": "2026-12-07"})
    assert resp.status_code == 200
    assert (await _reminder(client, rid))["remind_at"] == "2026-12-07T08:00:00"

    # Unplanning leaves the last fire time where it was: there is no start to follow.
    await client.patch(f"/api/tasks/{task_id}", json={"planned_date": None})
    assert (await _reminder(client, rid))["remind_at"] == "2026-12-07T08:00:00"


async def test_absolute_and_sent_reminders_do_not_move(client, session):
    event_id = await _event(client)
    other_id = await _event(client, start="2026-12-03T12:00:00", end="2026-12-03T13:00:00")
    absolute = (await _remind(client, event_id=event_id, remind_at="2026-12-03T08:00:00")).json()["id"]
    sent = (await _remind(client, event_id=event_id, offset_minutes=10)).json()["id"]
    other = (await _remind(client, event_id=other_id, offset_minutes=10)).json()["id"]
    await service.mark_sent(session, sent, datetime(2026, 12, 3, 9, 50))

    await client.post(f"/api/events/{event_id}/move", json={"start_at": "2026-12-05T10:00:00"})

    assert (await _reminder(client, absolute))["remind_at"] == "2026-12-03T08:00:00"
    assert (await _reminder(client, sent))["remind_at"] == "2026-12-03T09:50:00"
    assert (await _reminder(client, other))["remind_at"] == "2026-12-03T11:50:00"


# -- updating -----------------------------------------------------------------


async def test_update_offset_recomputes_and_remind_at_makes_absolute(client):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]

    patched = await client.patch(f"/api/reminders/{rid}", json={"offset_minutes": 60})
    assert patched.status_code == 200
    assert patched.json()["remind_at"] == "2026-12-03T09:00:00"

    absolute = await client.patch(f"/api/reminders/{rid}", json={"remind_at": "2026-12-02T20:00:00"})
    assert absolute.json()["offset_minutes"] is None
    assert absolute.json()["remind_at"] == "2026-12-02T20:00:00"

    both = await client.patch(
        f"/api/reminders/{rid}", json={"remind_at": "2026-12-02T20:00:00", "offset_minutes": 5}
    )
    assert both.status_code == 422


async def test_changing_the_time_of_a_sent_reminder_re_arms_it(client, session):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]
    await service.mark_sent(session, rid, NOW)
    await client.patch(f"/api/reminders/{rid}", json={"read": True})

    patched = (await client.patch(f"/api/reminders/{rid}", json={"offset_minutes": 30})).json()
    assert patched["sent_at"] is None
    assert patched["read_at"] is None


async def test_read_sets_and_clears_read_at(client):
    event_id = await _event(client)
    rid = (await _remind(client, event_id=event_id, offset_minutes=15)).json()["id"]

    read = (await client.patch(f"/api/reminders/{rid}", json={"read": True})).json()
    assert read["read_at"] is not None
    again = (await client.patch(f"/api/reminders/{rid}", json={"read": True})).json()
    assert again["read_at"] == read["read_at"]  # idempotent: keeps the first stamp
    unread = (await client.patch(f"/api/reminders/{rid}", json={"read": False})).json()
    assert unread["read_at"] is None
    assert (await client.patch(f"/api/reminders/{rid}", json={"read": None})).status_code == 422
