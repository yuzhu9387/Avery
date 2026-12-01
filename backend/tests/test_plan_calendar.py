"""Plans on the calendar: schedule, and keeping cards in step afterwards.

Dates are relative to the real today, because "this week or later" decides
whether the routine is materialized and "before today" decides missed.
"""

from datetime import date, timedelta

TODAY = date.today()


def d(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def _tag(client, name="Fitness", color="#8FA8A2") -> int:
    return (await client.post("/api/tags", json={"name": name, "color": color})).json()["id"]


async def _plan(client, **over) -> dict:
    body = {"title": "马拉松备赛"}
    body.update(over)
    response = await client.post("/api/plans", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def _detail(client, plan_id: int) -> dict:
    response = await client.get(f"/api/plans/{plan_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def _schedule(client, plan_id: int, **body):
    return await client.post(f"/api/plans/{plan_id}/schedule", json=body)


async def _events_on(client, day: str) -> list[dict]:
    next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    response = await client.get(
        "/api/events", params={"start": f"{day}T00:00:00", "end": f"{next_day}T00:00:00"}
    )
    return [e for e in response.json() if e["start_at"].startswith(day)]


async def _active_routine(client, start="06:00:00", end="07:00:00", name="晨间"):
    routine_id = (await client.post("/api/routines", json={"name": "Default"})).json()["id"]
    block = await client.post(
        f"/api/routines/{routine_id}/blocks",
        json={"days": [1, 2, 3, 4, 5, 6, 7], "start_time": start, "end_time": end, "task_name": name},
    )
    assert block.status_code == 201, block.text
    return routine_id


def _session(day: str, title="轻松跑 3 km", **over) -> dict:
    item = {"day": day, "title": title, "start_time": "08:15:00", "duration_minutes": 60}
    item.update(over)
    return item


# ------------------------------------------------------------------ schedule


async def test_schedule_creates_task_and_card(client):
    tag_id = await _tag(client)
    plan = await _plan(
        client,
        tag_ids=[tag_id],
        items=[_session(d(14), detail="可聊天强度", label="训练跑")],
    )
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"

    item = detail["items"][0]
    assert item["task_id"] is not None
    assert item["event_id"] is not None
    assert item["state"] == "scheduled"

    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert card["kind"] == "task"
    assert card["task_id"] == item["task_id"]
    assert card["title"] == "轻松跑 3 km"
    assert card["start_at"] == f"{d(14)}T08:15:00"
    assert card["end_at"] == f"{d(14)}T09:15:00"
    assert card["tag_ids"] == [tag_id]

    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["name"] == "轻松跑 3 km"
    assert task["notes"] == "可聊天强度"
    assert task["tag_ids"] == [tag_id]
    assert task["due_date"] == d(14)
    assert task["status"] == "todo"


async def test_item_without_time_uses_plan_default_and_60_minutes(client):
    plan = await _plan(
        client,
        default_start_time="07:00:00",
        items=[{"day": d(14), "title": "力量 A"}],
    )
    detail = (await _schedule(client, plan["id"])).json()
    card = (await client.get(f"/api/events/{detail['items'][0]['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(14)}T07:00:00", f"{d(14)}T08:00:00")


async def test_missing_time_is_422_and_creates_nothing(client):
    plan = await _plan(
        client, items=[_session(d(14)), {"day": d(15), "title": "力量 B"}]
    )
    untimed = next(i for i in (await _detail(client, plan["id"]))["items"] if i["start_time"] is None)
    response = await _schedule(client, plan["id"])
    assert response.status_code == 422
    assert str(untimed["id"]) in response.json()["detail"]
    assert (await client.get("/api/tasks")).json() == []
    after = await _detail(client, plan["id"])
    assert after["status"] == "draft"
    assert all(i["task_id"] is None for i in after["items"])


async def test_defaults_in_the_call_are_saved_on_the_plan(client):
    plan = await _plan(client, items=[{"day": d(14), "title": "力量 A"}])
    response = await _schedule(
        client, plan["id"], default_start_time="06:30:00", default_minutes=40
    )
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["default_start_time"] == "06:30:00"
    assert detail["default_minutes"] == 40
    card = (await client.get(f"/api/events/{detail['items'][0]['event_id']}")).json()
    assert (card["start_at"], card["end_at"]) == (f"{d(14)}T06:30:00", f"{d(14)}T07:10:00")


async def test_schedule_is_idempotent(client):
    plan = await _plan(client, items=[_session(d(14)), _session(d(15))])
    await _schedule(client, plan["id"])
    tasks_before = len((await client.get("/api/tasks")).json())
    cards_before = len(await _events_on(client, d(14))) + len(await _events_on(client, d(15)))
    again = await _schedule(client, plan["id"])
    assert again.status_code == 200
    assert len((await client.get("/api/tasks")).json()) == tasks_before == 2
    assert len(await _events_on(client, d(14))) + len(await _events_on(client, d(15))) == cards_before


async def test_schedule_recreates_a_missing_card_only(client):
    plan = await _plan(client, items=[_session(d(14))])
    item = (await _schedule(client, plan["id"])).json()["items"][0]
    assert (await client.delete(f"/api/events/{item['event_id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["items"][0]["state"] == "planned"

    again = (await _schedule(client, plan["id"])).json()["items"][0]
    assert again["task_id"] == item["task_id"]
    assert again["state"] == "scheduled"
    # SQLite may hand the deleted row's id to the new card, so check the card
    # itself rather than that its id changed.
    cards = await _events_on(client, d(14))
    assert [(c["kind"], c["task_id"]) for c in cards] == [("task", item["task_id"])]
    assert again["event_id"] == cards[0]["id"]
    assert len((await client.get("/api/tasks")).json()) == 1


async def test_done_item_is_not_rescheduled(client):
    plan = await _plan(client, items=[_session(d(14))])
    item = (await _schedule(client, plan["id"])).json()["items"][0]
    await client.patch(f"/api/tasks/{item['task_id']}", json={"status": "done"})
    await client.delete(f"/api/events/{item['event_id']}")

    again = (await _schedule(client, plan["id"])).json()["items"][0]
    assert again["state"] == "done"
    assert again["event_id"] is None
    assert await _events_on(client, d(14)) == []


async def test_schedule_by_phase(client):
    plan = await _plan(
        client,
        phases=[
            {"name": "W01", "start_date": d(14), "end_date": d(20)},
            {"name": "W02", "start_date": d(21), "end_date": d(27)},
        ],
        items=[_session(d(14)), _session(d(21))],
    )
    first_phase = plan["phases"][0]["id"]
    detail = (await _schedule(client, plan["id"], phase_id=first_phase)).json()
    by_day = {i["day"]: i for i in detail["items"]}
    assert by_day[d(14)]["task_id"] is not None
    assert by_day[d(21)]["task_id"] is None


async def test_schedule_by_item_ids(client):
    plan = await _plan(client, items=[_session(d(14)), _session(d(15))])
    items = (await _detail(client, plan["id"]))["items"]
    detail = (await _schedule(client, plan["id"], item_ids=[items[1]["id"]])).json()
    by_id = {i["id"]: i for i in detail["items"]}
    assert by_id[items[0]["id"]]["task_id"] is None
    assert by_id[items[1]["id"]]["task_id"] is not None


async def test_schedule_scope_is_validated(client):
    plan = await _plan(
        client,
        phases=[{"name": "W01", "start_date": d(14), "end_date": d(20)}],
        items=[_session(d(14))],
    )
    other = await _plan(client, title="other", items=[_session(d(14))])
    foreign_item = (await _detail(client, other["id"]))["items"][0]["id"]
    own_item = (await _detail(client, plan["id"]))["items"][0]["id"]

    both = await _schedule(
        client, plan["id"], phase_id=plan["phases"][0]["id"], item_ids=[own_item]
    )
    assert both.status_code == 422
    assert (await _schedule(client, plan["id"], phase_id="nope")).status_code == 422
    assert (await _schedule(client, plan["id"], item_ids=[foreign_item])).status_code == 422
    assert (await client.get("/api/tasks")).json() == []


async def test_two_items_same_day_same_time_get_separate_cards(client):
    plan = await _plan(
        client,
        items=[_session(d(14), "轻松跑 3 km", sort_order=0), _session(d(14), "力量 A", sort_order=1)],
    )
    items = (await _schedule(client, plan["id"])).json()["items"]
    assert [i["title"] for i in items] == ["轻松跑 3 km", "力量 A"]
    assert len({i["task_id"] for i in items}) == 2
    assert len({i["event_id"] for i in items}) == 2
    assert sorted(e["title"] for e in await _events_on(client, d(14))) == ["力量 A", "轻松跑 3 km"]


async def test_session_crossing_midnight(client):
    plan = await _plan(client, items=[_session(d(14), start_time="23:30:00", duration_minutes=60)])
    item = (await _schedule(client, plan["id"])).json()["items"][0]
    card = (await client.get(f"/api/events/{item['event_id']}")).json()
    assert card["start_at"] == f"{d(14)}T23:30:00"
    assert card["end_at"] == f"{d(15)}T00:30:00"
    assert item["effective_day"] == d(14)
    task = (await client.get(f"/api/tasks/{item['task_id']}")).json()
    assert task["due_date"] == d(15)


async def test_schedule_empty_plan_is_a_noop(client):
    plan = await _plan(client)
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200
    assert response.json()["status"] == "draft"


async def test_rest_and_skipped_items_are_not_scheduled(client):
    plan = await _plan(client, items=[_session(d(14)), {"day": d(15), "kind": "rest"}])
    session_item = next(
        i for i in (await _detail(client, plan["id"]))["items"] if i["kind"] == "session"
    )
    await client.patch(f"/api/plan-items/{session_item['id']}", json={"skipped": True})
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200
    assert response.json()["status"] == "draft"
    assert (await client.get("/api/tasks")).json() == []


async def test_routine_is_materialized_before_the_card(client):
    await _active_routine(client)
    plan = await _plan(client, items=[_session(d(21))])
    await _schedule(client, plan["id"])
    titles = sorted(e["title"] for e in await _events_on(client, d(21)))
    assert titles == ["晨间", "轻松跑 3 km"]


async def test_no_active_routine_is_not_an_error(client):
    plan = await _plan(client, items=[_session(d(21))])
    assert (await _schedule(client, plan["id"])).status_code == 200
    assert [e["title"] for e in await _events_on(client, d(21))] == ["轻松跑 3 km"]


async def test_past_week_is_not_materialized(client):
    await _active_routine(client)
    plan = await _plan(client, items=[_session(d(-14))])
    await _schedule(client, plan["id"])
    assert [e["title"] for e in await _events_on(client, d(-14))] == ["轻松跑 3 km"]


async def test_schedule_on_done_plan_is_409(client):
    plan = await _plan(client, status="done", outcome="achieved")
    assert (await _schedule(client, plan["id"])).status_code == 409


async def test_schedule_another_users_plan_is_404(make_client, client):
    plan = await _plan(client, items=[_session(d(14))])
    other = make_client()
    signup = {"email": "plans-cal-b@example.com", "password": "password-b1", "name": "B"}
    assert (await other.post("/api/auth/signup", json=signup)).status_code == 201
    assert (await _schedule(other, plan["id"])).status_code == 404
    assert (await client.get("/api/tasks")).json() == []
