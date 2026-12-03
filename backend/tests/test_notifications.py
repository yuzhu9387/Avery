"""The notification dropdown's API: a sent, undismissed reminder is a notification."""

from datetime import datetime

from app.scheduler.jobs import sweep_reminders


async def _event(client, title="Meet", start="2026-12-03T10:00:00", end="2026-12-03T11:00:00"):
    resp = await client.post("/api/events", json={"title": title, "start_at": start, "end_at": end})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _task(client, **body):
    resp = await client.post("/api/tasks", json={"name": "Form", **body})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _remind(client, **body) -> int:
    resp = await client.post("/api/reminders", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def test_notifications_list_sent_undismissed_newest_first(client, session):
    event_id = await _event(client)
    early = await _remind(client, event_id=event_id, remind_at="2026-12-03T08:00:00")
    late = await _remind(client, event_id=event_id, remind_at="2026-12-03T09:00:00")
    dismissed = await _remind(client, event_id=event_id, remind_at="2026-12-03T09:30:00")
    pending = await _remind(client, event_id=event_id, remind_at="2026-12-04T09:00:00")

    await sweep_reminders(session, datetime(2026, 12, 3, 8, 30))
    await sweep_reminders(session, datetime(2026, 12, 3, 9, 45))
    await client.patch(f"/api/reminders/{dismissed}", json={"dismissed_at": "2026-12-03T09:46:00"})

    items = (await client.get("/api/notifications")).json()
    assert [n["id"] for n in items] == [late, early]
    assert pending not in [n["id"] for n in items]
    assert items[0]["sent_at"] == "2026-12-03T09:45:00"
    assert items[0]["read_at"] is None


async def test_notification_target_summary_for_event_and_task(client, session):
    event_id = await _event(client, title="Standup")
    timed = await _task(client, name="Call bank", planned_date="2026-12-03", planned_time="14:00:00")
    untimed = await _task(client, name="Water plants", planned_date="2026-12-03", status="done")
    loose = await _task(client, name="Someday")
    await _remind(client, event_id=event_id, offset_minutes=15)
    await _remind(client, task_id=timed, offset_minutes=60)
    await _remind(client, task_id=untimed, offset_minutes=0)
    await _remind(client, task_id=loose, remind_at="2026-12-03T07:00:00")
    await sweep_reminders(session, datetime(2026, 12, 3, 23, 0))

    by_title = {n["target"]["title"]: n["target"] for n in (await client.get("/api/notifications")).json()}
    assert by_title["Standup"] == {
        "kind": "event", "id": event_id, "title": "Standup",
        "start_at": "2026-12-03T10:00:00", "timed": True, "done": False,
    }
    assert by_title["Call bank"] == {
        "kind": "task", "id": timed, "title": "Call bank",
        "start_at": "2026-12-03T14:00:00", "timed": True, "done": False,
    }
    assert by_title["Water plants"]["timed"] is False
    assert by_title["Water plants"]["start_at"] == "2026-12-03T09:00:00"
    assert by_title["Water plants"]["done"] is True
    assert by_title["Someday"]["start_at"] is None


async def test_archived_task_notifications_are_hidden(client, session):
    task_id = await _task(client)
    await _remind(client, task_id=task_id, remind_at="2026-12-03T07:00:00")
    await sweep_reminders(session, datetime(2026, 12, 3, 8, 0))
    assert len((await client.get("/api/notifications")).json()) == 1
    await client.delete(f"/api/tasks/{task_id}")
    assert (await client.get("/api/notifications")).json() == []


async def test_read_all_marks_only_unread_sent(client, session):
    event_id = await _event(client)
    a = await _remind(client, event_id=event_id, remind_at="2026-12-03T08:00:00")
    b = await _remind(client, event_id=event_id, remind_at="2026-12-03T08:10:00")
    pending = await _remind(client, event_id=event_id, remind_at="2026-12-09T08:00:00")
    await sweep_reminders(session, datetime(2026, 12, 3, 9, 0))
    first_read = (await client.patch(f"/api/reminders/{a}", json={"read": True})).json()["read_at"]

    resp = await client.post("/api/notifications/read-all")
    assert resp.status_code == 200
    assert resp.json() == {"updated": 1}

    items = {n["id"]: n for n in (await client.get("/api/notifications")).json()}
    assert items[a]["read_at"] == first_read
    assert items[b]["read_at"] is not None
    assert (await client.get(f"/api/reminders/{pending}")).json()["read_at"] is None


async def test_notifications_limit(client, session):
    event_id = await _event(client)
    for minute in range(5):
        await _remind(client, event_id=event_id, remind_at=f"2026-12-03T08:0{minute}:00")
    await sweep_reminders(session, datetime(2026, 12, 3, 9, 0))
    assert len((await client.get("/api/notifications", params={"limit": 2})).json()) == 2
    assert (await client.get("/api/notifications", params={"limit": 0})).status_code == 422


async def test_notifications_are_per_user(client, make_client, session):
    event_id = await _event(client)
    await _remind(client, event_id=event_id, remind_at="2026-12-03T08:00:00")
    await sweep_reminders(session, datetime(2026, 12, 3, 9, 0))

    other = make_client()
    await other.post(
        "/api/auth/signup",
        json={"email": "b@example.com", "password": "password123", "name": "B"},
    )
    assert (await other.get("/api/notifications")).json() == []
    assert (await other.post("/api/notifications/read-all")).json() == {"updated": 0}
    assert (await client.get("/api/notifications")).json()[0]["read_at"] is None
