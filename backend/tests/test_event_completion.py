from datetime import datetime


async def _event(client, *, name="Work block", start="2026-08-03T09:00:00",
                 end="2026-08-03T10:00:00"):
    res = await client.post(
        "/api/events",
        json={"title": name, "start_at": start, "end_at": end, "tag_ids": []},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_two_event_cards_with_one_name_carry_no_task(client):
    """Plain event cards (kind='event') no longer mint or reuse a Task by name —
    each stands on its own, carrying its own title."""
    a = await _event(client, name="Standup", start="2026-08-03T09:00:00",
                     end="2026-08-03T09:15:00")
    b = await _event(client, name="Standup", start="2026-08-04T09:00:00",
                     end="2026-08-04T09:15:00")
    assert a["task_id"] is None
    assert b["task_id"] is None
    assert a["title"] == b["title"] == "Standup"


async def test_complete_sets_the_timestamp_and_is_idempotent(client):
    event = await _event(client)
    first = await client.post(f"/api/events/{event['id']}/complete")
    assert first.status_code == 200
    assert first.json()["completed_at"] is not None

    second = await client.post(f"/api/events/{event['id']}/complete")
    assert second.status_code == 200
    # Completing twice must not slide the timestamp forward — a double-click that
    # lands twice would otherwise rewrite when the work happened.
    assert second.json()["completed_at"] == first.json()["completed_at"]


async def test_uncomplete_clears_the_timestamp_and_is_idempotent(client):
    event = await _event(client)
    await client.post(f"/api/events/{event['id']}/complete")
    cleared = await client.post(f"/api/events/{event['id']}/uncomplete")
    assert cleared.json()["completed_at"] is None
    again = await client.post(f"/api/events/{event['id']}/uncomplete")
    assert again.status_code == 200
    assert again.json()["completed_at"] is None


async def test_completing_an_event_card_has_no_task_to_touch(client):
    """A plain event card has no task_id at all, so completing it cannot sync
    (or accidentally mint) any task."""
    event = await _event(client, name="Dentist")
    assert event["task_id"] is None
    completed = await client.post(f"/api/events/{event['id']}/complete")
    assert completed.status_code == 200
    assert completed.json()["task_id"] is None

    tasks = (await client.get("/api/tasks")).json()
    assert not any(t["name"] == "Dentist" for t in tasks)


async def test_complete_on_a_missing_event_is_404(client):
    assert (await client.post("/api/events/9999/complete")).status_code == 404


async def test_editing_a_lark_mirror_is_refused_as_a_client_error(client, session):
    """Lark write-back does not exist, which is a fact about the request, not a
    gateway failure. It used to answer 502 — a status CDNs treat as a broken
    origin: Cloudflare replaced the JSON body with its own HTML page, and the
    frontend surfaced "Unexpected token '<'" instead of the reason. A 4xx says
    the same thing and travels intact.
    """
    from datetime import datetime

    from app.models import Event

    me = (await client.get("/api/auth/me")).json()
    mirror = Event(
        user_id=me["id"], title="PM System会",
        start_at=datetime(2026, 8, 19, 14, 30), end_at=datetime(2026, 8, 19, 15, 0),
        tag_ids=[], source="lark", external_id="lark-evt-1",
        all_day=False, notes="",
    )
    session.add(mirror)
    await session.commit()

    resp = await client.patch(f"/api/events/{mirror.id}", json={"title": "renamed"})

    assert resp.status_code == 422, resp.text
    assert "lark" in resp.json()["detail"].lower()
