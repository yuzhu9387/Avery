"""A repeating task is one thing on lists: collapse_series keeps one row per series.
(Review finding 2: a daily task otherwise floods the board, pickers and agents.)"""

from datetime import date, timedelta

TODAY = date.today()


async def _series(client, start, name="Water plants"):
    resp = await client.post("/api/tasks", json={
        "name": name, "planned_date": start.isoformat(), "repeat": {"freq": "daily"},
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_collapse_keeps_the_earliest_open_occurrence(client):
    await _series(client, TODAY - timedelta(days=3))
    await client.post("/api/tasks", json={"name": "One-off"})
    raw = (await client.get("/api/tasks")).json()
    assert sum(t["name"] == "Water plants" for t in raw) > 10
    rows = (await client.get("/api/tasks", params={"collapse_series": True})).json()
    plants = [t for t in rows if t["name"] == "Water plants"]
    assert len(plants) == 1
    assert plants[0]["planned_date"] == (TODAY - timedelta(days=3)).isoformat()
    assert any(t["name"] == "One-off" for t in rows)


async def test_ticking_the_shown_occurrence_shows_the_next(client):
    await _series(client, TODAY)
    first = [t for t in (await client.get("/api/tasks", params={"collapse_series": True})).json()][0]
    await client.patch(f"/api/tasks/{first['id']}", json={"status": "done"})
    rows = (await client.get("/api/tasks", params={"collapse_series": True})).json()
    open_rows = [t for t in rows if t["status"] != "done"]
    assert [t["planned_date"] for t in open_rows] == [(TODAY + timedelta(days=1)).isoformat()]


async def test_collapse_with_overdue_lists_each_series_once(client):
    await _series(client, TODAY - timedelta(days=5))
    await _series(client, TODAY - timedelta(days=2), name="Stretch")
    rows = (await client.get("/api/tasks", params={"collapse_series": True, "overdue_on": TODAY.isoformat()})).json()
    assert sorted(t["name"] for t in rows) == ["Stretch", "Water plants"]
