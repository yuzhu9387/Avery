"""Tasks and events are separate: an event carries no link to a to-do, and nothing
(title, notes, done state) flows between them."""


async def _task(client, name="Form"):
    return (await client.post("/api/tasks", json={"name": name})).json()


async def _event(client, **body):
    payload = {"title": "Work on it", "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00"}
    resp = await client.post("/api/events", json={**payload, **body})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_task_name_is_a_title_alias_and_mints_nothing(client):
    before = len((await client.get("/api/tasks")).json())
    resp = await client.post(
        "/api/events",
        json={"task_name": "Dentist", "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00"},
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "Dentist"
    assert "task_id" not in resp.json()
    assert len((await client.get("/api/tasks")).json()) == before


async def test_kind_field_is_rejected_or_ignored(client):
    before = len((await client.get("/api/tasks")).json())
    resp = await client.post(
        "/api/events",
        json={"title": "x", "kind": "task", "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00"},
    )
    assert resp.status_code in (201, 422)
    assert "kind" not in resp.json()
    assert len((await client.get("/api/tasks")).json()) == before


async def test_patching_event_tags_to_empty_clears_them(client):
    tag = (await client.post("/api/tags", json={"name": "Admin", "color": "#888888"})).json()
    event = await _event(client, tag_ids=[tag["id"]])
    patched = await client.patch(f"/api/events/{event['id']}", json={"tag_ids": []})
    assert patched.json()["tag_ids"] == []


async def test_roll_over_route_is_gone(client):
    resp = await client.post("/api/events/roll-over", json={"event_ids": [1], "to_date": "2026-12-03"})
    assert resp.status_code == 410
    assert "tasks/re-plan" in resp.json()["detail"]


