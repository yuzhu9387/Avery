from datetime import date, datetime, time

from app.models import Task
from app.services.tasks import task_window


async def _task(client, **body):
    resp = await client.post("/api/tasks", json={"name": "Fill the form", **body})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_create_with_planned_date_and_time(client):
    task = await _task(client, planned_date="2026-12-03", planned_time="14:30:00")
    assert task["planned_date"] == "2026-12-03"
    assert task["planned_time"] == "14:30:00"


async def test_planned_time_without_date_is_rejected(client):
    resp = await client.post("/api/tasks", json={"name": "x", "planned_time": "09:00:00"})
    assert resp.status_code == 422

    task = await _task(client, planned_date="2026-12-03", planned_time="09:00:00")
    patch = await client.patch(f"/api/tasks/{task['id']}", json={"planned_date": None})
    assert patch.status_code == 422
    # Nothing half-applied: the row still has both.
    again = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert again["planned_date"] == "2026-12-03"


async def test_clearing_planned_date_via_null(client):
    task = await _task(client, planned_date="2026-12-03", planned_time="09:00:00")
    patch = await client.patch(
        f"/api/tasks/{task['id']}", json={"planned_date": None, "planned_time": None}
    )
    assert patch.status_code == 200
    assert patch.json()["planned_date"] is None
    assert patch.json()["planned_time"] is None


async def test_list_by_planned_range_is_half_open(client):
    await _task(client, name="mon", planned_date="2026-11-30")
    await _task(client, name="sun", planned_date="2026-12-06")
    await _task(client, name="next mon", planned_date="2026-12-07")
    await _task(client, name="none")
    rows = (
        await client.get(
            "/api/tasks", params={"planned_from": "2026-11-30", "planned_to": "2026-12-07"}
        )
    ).json()
    assert sorted(t["name"] for t in rows) == ["mon", "sun"]


async def test_unscheduled_lists_tasks_without_planned_date(client):
    await _task(client, name="planned", planned_date="2026-12-01")
    await _task(client, name="loose")
    rows = (await client.get("/api/tasks", params={"unscheduled": True})).json()
    assert [t["name"] for t in rows] == ["loose"]


async def test_overdue_on_excludes_done_and_archived(client):
    await _task(client, name="late", planned_date="2026-11-28")
    await _task(client, name="late but done", planned_date="2026-11-28", status="done")
    archived = await _task(client, name="late archived", planned_date="2026-11-28")
    await client.delete(f"/api/tasks/{archived['id']}")
    await _task(client, name="today", planned_date="2026-12-02")
    rows = (await client.get("/api/tasks", params={"overdue_on": "2026-12-02"})).json()
    assert [t["name"] for t in rows] == ["late"]


def test_task_window_defaults_to_30_minutes():
    assert task_window(Task(name="x", planned_date=None, planned_time=None)) is None
    assert task_window(Task(name="x", planned_date=date(2026, 12, 2), planned_time=None)) is None
    start, end = task_window(
        Task(name="x", planned_date=date(2026, 12, 2), planned_time=time(23, 45))
    )
    assert start == datetime(2026, 12, 2, 23, 45)
    assert end == datetime(2026, 12, 3, 0, 15)
    _, end = task_window(
        Task(name="x", planned_date=date(2026, 12, 2), planned_time=time(9), est_minutes=90)
    )
    assert end == datetime(2026, 12, 2, 10, 30)
