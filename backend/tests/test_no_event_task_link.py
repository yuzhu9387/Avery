"""Tasks and events are fully separate (user decision 2026-12-02): an event carries no
link to a to-do, and a task's time spent is its own planned slots."""

from datetime import date, datetime, timedelta


async def test_event_carries_no_task_link(client):
    task = (await client.post("/api/tasks", json={"name": "Form"})).json()
    resp = await client.post("/api/events", json={
        "title": "Work", "task_id": task["id"],
        "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00",
    })
    assert resp.status_code == 201, resp.text
    assert "task_id" not in resp.json()


async def test_event_needs_its_own_title(client):
    resp = await client.post("/api/events", json={
        "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00",
    })
    assert resp.status_code == 422


async def test_task_time_spent_is_its_past_planned_slots(client):
    today = date.today()
    past = today - timedelta(days=1)
    task = (await client.post("/api/tasks", json={
        "name": "Form", "planned_date": past.isoformat(), "planned_time": "09:00:00", "est_minutes": 45,
    })).json()
    stats = (await client.get(f"/api/tasks/{task['id']}/stats")).json()
    assert stats["minutes_all_time"] == 45
    future = (await client.post("/api/tasks", json={
        "name": "Later", "planned_date": (today + timedelta(days=3)).isoformat(), "planned_time": "09:00:00",
    })).json()
    assert (await client.get(f"/api/tasks/{future['id']}/stats")).json()["minutes_all_time"] == 0


async def test_repeating_task_time_spent_sums_its_past_occurrences(client):
    start = date.today() - timedelta(days=3)
    task = (await client.post("/api/tasks", json={
        "name": "Stretch", "planned_date": start.isoformat(), "planned_time": "07:00:00",
        "est_minutes": 20, "repeat": {"freq": "daily"},
    })).json()
    stats = (await client.get(f"/api/tasks/{task['id']}/stats")).json()
    # Three past days (start, +1, +2); today's 07:00 slot may or may not have started.
    assert stats["minutes_all_time"] in (60, 80)
