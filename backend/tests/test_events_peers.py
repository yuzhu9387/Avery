"""Tasks and events are peers: an event's task_id only links time spent; nothing
flows between the two. See docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md."""


async def _task(client, name="Form"):
    return (await client.post("/api/tasks", json={"name": name})).json()


async def _event(client, **body):
    payload = {"title": "Work on it", "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00"}
    resp = await client.post("/api/events", json={**payload, **body})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_completing_a_linked_event_leaves_the_task_open(client):
    task = await _task(client)
    event = await _event(client, task_id=task["id"])
    await client.post(f"/api/events/{event['id']}/complete")
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["status"] == "todo"


async def test_completing_the_task_leaves_linked_events_alone(client):
    task = await _task(client)
    event = await _event(client, task_id=task["id"])
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    assert (await client.get(f"/api/events/{event['id']}")).json()["completed_at"] is None


async def test_event_title_never_follows_task_rename(client):
    task = await _task(client)
    event = await _event(client, task_id=task["id"])
    await client.patch(f"/api/tasks/{task['id']}", json={"name": "Renamed"})
    assert (await client.get(f"/api/events/{event['id']}")).json()["title"] == "Work on it"


async def test_task_name_is_a_title_alias_and_mints_nothing(client):
    before = len((await client.get("/api/tasks")).json())
    resp = await client.post(
        "/api/events",
        json={"task_name": "Dentist", "start_at": "2026-12-03T09:00:00", "end_at": "2026-12-03T10:00:00"},
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "Dentist"
    assert resp.json()["task_id"] is None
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


async def test_linked_event_copies_task_tags_once(client):
    tag = (await client.post("/api/tags", json={"name": "Admin", "color": "#888888"})).json()
    other = (await client.post("/api/tags", json={"name": "Home", "color": "#999999"})).json()
    task = (await client.post("/api/tasks", json={"name": "Form", "tag_ids": [tag["id"]]})).json()
    event = await _event(client, task_id=task["id"])
    assert event["tag_ids"] == [tag["id"]]
    await client.patch(f"/api/tasks/{task['id']}", json={"tag_ids": [other["id"]]})
    assert (await client.get(f"/api/events/{event['id']}")).json()["tag_ids"] == [tag["id"]]


async def test_patching_event_tags_to_empty_clears_them(client):
    tag = (await client.post("/api/tags", json={"name": "Admin", "color": "#888888"})).json()
    task = (await client.post("/api/tasks", json={"name": "Form", "tag_ids": [tag["id"]]})).json()
    event = await _event(client, task_id=task["id"])
    patched = await client.patch(f"/api/events/{event['id']}", json={"tag_ids": []})
    assert patched.json()["tag_ids"] == []


async def test_roll_over_route_is_gone(client):
    resp = await client.post("/api/events/roll-over", json={"event_ids": [1], "to_date": "2026-12-03"})
    assert resp.status_code == 410
    assert "tasks/re-plan" in resp.json()["detail"]


async def test_event_task_link_can_be_set_and_cleared(client):
    task = await _task(client)
    event = await _event(client)
    linked = await client.patch(f"/api/events/{event['id']}", json={"task_id": task["id"]})
    assert linked.status_code == 200 and linked.json()["task_id"] == task["id"]
    # Linking never renames the event or changes the task.
    assert linked.json()["title"] == "Work on it"
    cleared = await client.patch(f"/api/events/{event['id']}", json={"task_id": None})
    assert cleared.status_code == 200 and cleared.json()["task_id"] is None


async def test_event_task_link_rejects_another_users_or_missing_task(client):
    event = await _event(client)
    resp = await client.patch(f"/api/events/{event['id']}", json={"task_id": 99999})
    assert resp.status_code == 404
