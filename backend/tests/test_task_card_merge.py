"""A task card's title, notes and completion are its Task's.

Spec: docs/superpowers/specs/2026-12-01-task-card-merge-design.md. The card is the
task's placement on the calendar; everything about *what* the to-do is lives on the
task, so the two cannot disagree. Tags deliberately stay on the card (they record
what the logged time counted as).
"""


async def _card(client, title: str = "Run") -> dict:
    resp = await client.post(
        "/api/events",
        json={
            "title": title,
            "kind": "task",
            "start_at": "2026-08-03T09:00:00",
            "end_at": "2026-08-03T10:00:00",
            "tag_ids": [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ------------------------------------------------------------------ read side


async def test_card_title_follows_its_task(client):
    card = await _card(client, "Run")
    await client.patch(f"/api/tasks/{card['task_id']}", json={"name": "Long run"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["title"] == "Long run"
    week = (await client.get("/api/weeks/2026-08-03")).json()
    assert [e["title"] for e in week["events"] if e["id"] == card["id"]] == ["Long run"]


async def test_card_notes_come_from_its_task(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"notes": "8 x 400m"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["notes"] == "8 x 400m"


async def test_card_shows_done_when_its_task_is_done(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"status": "done"})
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is not None


async def test_work_session_keeps_its_own_title(client):
    task = (await client.post("/api/tasks", json={"name": "Report", "tag_ids": []})).json()
    session_ev = (
        await client.post(
            "/api/events",
            json={
                "title": "Session 1",
                "kind": "event",
                "task_id": task["id"],
                "start_at": "2026-08-03T09:00:00",
                "end_at": "2026-08-03T10:00:00",
                "tag_ids": [],
            },
        )
    ).json()
    await client.patch(f"/api/tasks/{task['id']}", json={"name": "Quarterly report"})
    assert (await client.get(f"/api/events/{session_ev['id']}")).json()["title"] == "Session 1"


async def test_roll_over_refuses_a_card_whose_task_is_done(client):
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"status": "done"})
    resp = await client.post(
        "/api/events/roll-over", json={"event_ids": [card["id"]], "to_date": "2026-08-04"}
    )
    assert resp.status_code == 422
    assert "already complete" in resp.text


async def test_every_event_route_resolves_a_card(client):
    """Review Focus 1: no event-returning route may hand back an unloaded task."""
    card = await _card(client, "Run")
    await client.patch(f"/api/tasks/{card['task_id']}", json={"name": "Long run"})
    cid = card["id"]
    routes = [
        ("GET", f"/api/events/{cid}", None),
        ("GET", "/api/events?start=2026-08-03T00:00:00&end=2026-08-04T00:00:00", None),
        (
            "PATCH",
            f"/api/events/{cid}",
            {"start_at": "2026-08-03T09:30:00", "end_at": "2026-08-03T10:30:00"},
        ),
        ("POST", f"/api/events/{cid}/move", {"start_at": "2026-08-03T11:00:00"}),
        ("POST", f"/api/events/{cid}/complete", None),
        ("POST", f"/api/events/{cid}/uncomplete", None),
        ("POST", "/api/events/roll-over", {"event_ids": [cid], "to_date": "2026-08-05"}),
    ]
    for method, path, body in routes:
        resp = await client.request(method, path, json=body)
        assert resp.status_code == 200, f"{method} {path}: {resp.text}"
        payload = resp.json()
        rows = payload if isinstance(payload, list) else [payload]
        assert any(r.get("title") == "Long run" for r in rows), f"{method} {path}: {payload}"


# ----------------------------------------------------------------- write side

import pytest_asyncio  # noqa: E402


@pytest_asyncio.fixture
async def seeded_tag_ids(client) -> list[int]:
    ids = []
    for name, color in (("A", "#AA5566"), ("B", "#5566AA")):
        resp = await client.post("/api/tags", json={"name": name, "color": color})
        assert resp.status_code == 201, resp.text
        ids.append(resp.json()["id"])
    return ids


async def test_editing_a_cards_title_renames_its_task(client):
    card = await _card(client, "Run")
    await client.patch(f"/api/events/{card['id']}", json={"title": "Tempo run"})
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["name"] == "Tempo run"


async def test_editing_a_cards_notes_edits_its_task(client):
    card = await _card(client)
    await client.patch(f"/api/events/{card['id']}", json={"notes": "keep HR < 150"})
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["notes"] == "keep HR < 150"


async def test_completing_a_card_writes_only_the_task(client, session):
    from app.models import Event

    card = await _card(client)
    await client.post(f"/api/events/{card['id']}/complete")
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["status"] == "done"
    row = await session.get(Event, card["id"])
    await session.refresh(row)
    assert row.completed_at is None  # the card row holds no copy
    assert row.effective_completed_at is not None


async def test_uncompleting_a_card_reopens_its_task(client):
    card = await _card(client)
    await client.post(f"/api/events/{card['id']}/complete")
    await client.post(f"/api/events/{card['id']}/uncomplete")
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["status"] == "todo"
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is None


async def test_task_card_creation_puts_notes_on_the_task(client, session):
    from app.models import Event

    resp = await client.post(
        "/api/events",
        json={
            "title": "Run",
            "kind": "task",
            "notes": "easy pace",
            "start_at": "2026-08-03T09:00:00",
            "end_at": "2026-08-03T10:00:00",
            "tag_ids": [],
        },
    )
    card = resp.json()
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["notes"] == "easy pace"
    row = await session.get(Event, card["id"])
    await session.refresh(row)
    assert (row.title, row.notes) == ("", "")


async def test_card_for_an_existing_task_appends_notes(client):
    task = (
        await client.post("/api/tasks", json={"name": "Run", "notes": "plan A", "tag_ids": []})
    ).json()
    await client.post(
        "/api/events",
        json={
            "kind": "task",
            "task_id": task["id"],
            "notes": "plan B",
            "start_at": "2026-08-03T09:00:00",
            "end_at": "2026-08-03T10:00:00",
            "tag_ids": [],
        },
    )
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["notes"] == "plan A\n\nplan B"


async def test_editing_a_cards_tags_edits_the_card_not_the_task(client, seeded_tag_ids):
    card = await _card(client)
    await client.patch(f"/api/events/{card['id']}", json={"tag_ids": [seeded_tag_ids[0]]})
    assert (await client.get(f"/api/events/{card['id']}")).json()["tag_ids"] == [seeded_tag_ids[0]]
    assert (await client.get(f"/api/tasks/{card['task_id']}")).json()["tag_ids"] == []


async def test_changing_a_tasks_tags_does_not_change_an_existing_cards_tags(client, seeded_tag_ids):
    """Pins the Task Board anti-goal: recategorising a task must not rewrite logged time."""
    card = await _card(client)
    await client.patch(f"/api/tasks/{card['task_id']}", json={"tag_ids": [seeded_tag_ids[0]]})
    assert (await client.get(f"/api/events/{card['id']}")).json()["tag_ids"] == []


async def test_completing_an_archived_tasks_card_shows_done_but_stays_archived(client):
    """Ruling: completion never un-archives, but the card must not silently ignore
    "Mark done" — the archived task records when it was finished."""
    card = await _card(client)
    await client.delete(f"/api/tasks/{card['task_id']}")  # archive
    await client.post(f"/api/events/{card['id']}/complete")
    task = (await client.get(f"/api/tasks/{card['task_id']}")).json()
    assert task["status"] == "archived"
    assert (await client.get(f"/api/events/{card['id']}")).json()["completed_at"] is not None


async def test_card_for_an_existing_task_keeps_the_tasks_name(client):
    """Ruling: scheduling an existing to-do never renames it."""
    task = (await client.post("/api/tasks", json={"name": "Run", "tag_ids": []})).json()
    card = (
        await client.post(
            "/api/events",
            json={
                "kind": "task",
                "task_id": task["id"],
                "title": "Something else",
                "start_at": "2026-08-03T09:00:00",
                "end_at": "2026-08-03T10:00:00",
                "tag_ids": [],
            },
        )
    ).json()
    assert card["title"] == "Run"
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["name"] == "Run"
