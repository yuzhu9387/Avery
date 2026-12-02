"""Plan sessions on the calendar: Put on calendar, and keeping cards in step
when a session is edited, skipped, removed or recategorized.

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
    body = {"title": "Half marathon"}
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


async def _event(client, event_id: int) -> dict:
    return (await client.get(f"/api/events/{event_id}")).json()


async def _active_routine(client, start="06:00:00", end="07:00:00", name="Morning"):
    routine_id = (await client.post("/api/routines", json={"name": "Default"})).json()["id"]
    block = await client.post(
        f"/api/routines/{routine_id}/blocks",
        json={"days": [1, 2, 3, 4, 5, 6, 7], "start_time": start, "end_time": end, "task_name": name},
    )
    assert block.status_code == 201, block.text
    return routine_id


def _run(day: str, title="Easy run 8 km", **over) -> dict:
    task = {"day": day, "title": title, "time": "08:15", "minutes": 60}
    task.update(over)
    return task


async def _placed(client, *tasks, **plan_over) -> tuple[dict, list[dict]]:
    """A plan with these sessions, all put on the calendar (past ones included)."""
    plan = await _plan(client, tasks=list(tasks), **plan_over)
    ids = [t["id"] for t in (await _detail(client, plan["id"]))["tasks"]]
    response = await _schedule(client, plan["id"], task_ids=ids)
    assert response.status_code == 200, response.text
    return plan, response.json()["tasks"]


# ------------------------------------------------------------------ schedule


async def test_schedule_creates_a_card_for_the_task(client):
    tag_id = await _tag(client)
    plan = await _plan(client, tag_ids=[tag_id], tasks=[_run(d(14), notes="Conversational")])
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"
    task = detail["tasks"][0]
    assert task["state"] == "scheduled"
    card = await _event(client, task["event_id"])
    assert card["kind"] == "task"
    assert card["task_id"] == task["id"]
    assert card["title"] == "Easy run 8 km"
    assert card["start_at"] == f"{d(14)}T08:15:00"
    assert card["end_at"] == f"{d(14)}T09:15:00"
    assert card["tag_ids"] == [tag_id]
    assert card["source"] == "manual"


async def test_schedule_is_idempotent(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    await _schedule(client, plan["id"])
    await _schedule(client, plan["id"])
    assert len(await _events_on(client, d(3))) == 1


async def test_without_a_list_past_sessions_stay_off(client):
    plan = await _plan(client, tasks=[_run(d(-2)), _run(d(2), title="Tempo")])
    detail = (await _schedule(client, plan["id"])).json()
    states = {t["title"]: t["state"] for t in detail["tasks"]}
    assert states == {"Easy run 8 km": "missed", "Tempo": "scheduled"}
    assert await _events_on(client, d(-2)) == []


async def test_with_a_list_exactly_those_are_placed_past_ones_too(client):
    plan = await _plan(client, tasks=[_run(d(-2)), _run(d(2), title="Tempo"), _run(d(4), title="Long")])
    tasks = (await _detail(client, plan["id"]))["tasks"]
    past, tempo, long = (t["id"] for t in tasks)
    detail = (await _schedule(client, plan["id"], task_ids=[past, long])).json()
    states = {t["id"]: t["state"] for t in detail["tasks"]}
    assert states[tempo] == "planned"
    assert states[long] == "scheduled"
    assert len(await _events_on(client, d(-2))) == 1


async def test_a_task_in_another_plan_is_refused(client):
    plan = await _plan(client, tasks=[_run(d(2))])
    other = await _plan(client, tasks=[_run(d(2))])
    foreign = (await _detail(client, other["id"]))["tasks"][0]["id"]
    assert (await _schedule(client, plan["id"], task_ids=[foreign])).status_code == 422


async def test_untimed_sessions_need_a_default_and_nothing_is_written_first(client):
    plan = await _plan(client, tasks=[_run(d(2), time=None), _run(d(3), title="Tempo")])
    response = await _schedule(client, plan["id"], default_minutes=30)
    assert response.status_code == 422
    assert "default time" in response.json()["detail"]
    detail = await _detail(client, plan["id"])
    assert detail["default_minutes"] is None
    assert all(t["event_id"] is None for t in detail["tasks"])

    ok = await _schedule(client, plan["id"], default_start_time="06:30", default_minutes=30)
    assert ok.status_code == 200
    cards = await _events_on(client, d(2))
    assert cards[0]["start_at"] == f"{d(2)}T06:30:00"
    assert cards[0]["end_at"] == f"{d(2)}T07:30:00"  # its own 60 minutes win
    assert ok.json()["default_start_time"] == "06:30:00"


async def test_skipped_done_and_carded_sessions_are_not_placed(client):
    plan = await _plan(client, tasks=[_run(d(2)), _run(d(3), title="Tempo"), _run(d(4), title="Long")])
    a, b, c = (await _detail(client, plan["id"]))["tasks"]
    await client.patch(f"/api/plan-tasks/{a['id']}", json={"skipped": True})
    await client.patch(f"/api/tasks/{b['id']}", json={"status": "done"})
    created = (await _schedule(client, plan["id"])).json()["tasks"]
    states = {t["id"]: t["state"] for t in created}
    assert states == {a["id"]: "skipped", b["id"]: "done", c["id"]: "scheduled"}
    assert await _events_on(client, d(2)) == []
    assert await _events_on(client, d(3)) == []


async def test_agent_tokens_make_agent_cards(client):
    token = (await client.post("/api/agent-tokens", json={"name": "claude"})).json()["token"]
    plan = await _plan(client, tasks=[_run(d(5))])
    response = await client.post(
        f"/api/plans/{plan['id']}/schedule", json={}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200, response.text
    card = await _event(client, response.json()["tasks"][0]["event_id"])
    assert card["source"] == "agent"


async def test_schedule_on_a_finished_plan_is_409(client):
    plan = await _plan(client, status="done", outcome="achieved")
    assert (await _schedule(client, plan["id"])).status_code == 409


async def test_routine_is_materialized_before_the_card(client):
    await _active_routine(client)
    plan = await _plan(client, tasks=[_run(d(21))])
    await _schedule(client, plan["id"])
    titles = sorted(e["title"] for e in await _events_on(client, d(21)))
    assert titles == ["Easy run 8 km", "Morning"]


async def test_no_active_routine_is_not_an_error(client):
    plan = await _plan(client, tasks=[_run(d(21))])
    assert (await _schedule(client, plan["id"])).status_code == 200
    assert [e["title"] for e in await _events_on(client, d(21))] == ["Easy run 8 km"]


async def test_a_past_week_is_not_materialized(client):
    await _active_routine(client)
    await _placed(client, _run(d(-14)))
    assert [e["title"] for e in await _events_on(client, d(-14))] == ["Easy run 8 km"]


# --------------------------------------------------------------- editing


async def test_a_new_day_moves_the_card_and_keeps_its_time(client):
    _, (task,) = await _placed(client, _run(d(3)))
    response = await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(5)})
    assert response.status_code == 200, response.text
    card = await _event(client, task["event_id"])
    assert card["start_at"] == f"{d(5)}T08:15:00"
    assert card["end_at"] == f"{d(5)}T09:15:00"
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["due_date"] == d(5)


async def test_a_new_time_keeps_a_dragged_cards_day(client):
    _, (task,) = await _placed(client, _run(d(3)))
    await client.patch(
        f"/api/events/{task['event_id']}",
        json={"start_at": f"{d(4)}T08:15:00", "end_at": f"{d(4)}T09:15:00"},
    )
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": "06:30"})
    card = await _event(client, task["event_id"])
    assert card["start_at"] == f"{d(4)}T06:30:00"
    assert card["end_at"] == f"{d(4)}T07:30:00"
    # The due date follows the card the plan shows.
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["due_date"] == d(4)


async def test_new_minutes_keep_the_start(client):
    _, (task,) = await _placed(client, _run(d(3)))
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"minutes": 90})
    card = await _event(client, task["event_id"])
    assert card["start_at"] == f"{d(3)}T08:15:00"
    assert card["end_at"] == f"{d(3)}T09:45:00"


async def test_a_new_title_shows_on_the_card(client):
    _, (task,) = await _placed(client, _run(d(3)))
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"title": "Recovery run"})
    assert (await _event(client, task["event_id"]))["title"] == "Recovery run"


async def test_a_done_session_keeps_its_time_and_cannot_be_skipped(client):
    _, (task,) = await _placed(client, _run(d(-1)))
    await client.post(f"/api/events/{task['event_id']}/complete")
    assert (await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(2)})).status_code == 422
    assert (await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": True})).status_code == 422
    result = await client.patch(f"/api/plan-tasks/{task['id']}", json={"result": "52:10"})
    assert result.status_code == 200
    assert result.json()["result"] == "52:10"


async def test_moving_into_an_untouched_week_keeps_its_routine(client):
    await _active_routine(client)
    _, (task,) = await _placed(client, _run(d(1)))
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(28)})
    titles = sorted(e["title"] for e in await _events_on(client, d(28)))
    assert titles == ["Easy run 8 km", "Morning"]


# ----------------------------------------------------------------- skipping


async def test_skip_takes_it_off_the_calendar_and_unskip_brings_the_todo_back(client):
    plan, (task,) = await _placed(client, _run(d(3)))
    skipped = await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": True})
    assert skipped.status_code == 200, skipped.text
    assert skipped.json()["state"] == "skipped"
    assert skipped.json()["event_id"] is None
    assert await _events_on(client, d(3)) == []
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["status"] == "archived"

    back = await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": False})
    assert back.json()["state"] == "planned"
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["status"] == "todo"
    # Put on calendar places it again.
    again = (await _schedule(client, plan["id"])).json()["tasks"][0]
    assert again["state"] == "scheduled"


# ----------------------------------------------------------------- removing


async def test_removing_an_open_session_archives_and_detaches_it(client):
    plan, (task,) = await _placed(client, _run(d(3)))
    assert (await client.delete(f"/api/plan-tasks/{task['id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["tasks"] == []
    row = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert row["status"] == "archived"
    assert row["plan_id"] is None
    assert await _events_on(client, d(3)) == []


async def test_removing_a_done_session_keeps_it_and_its_card(client):
    plan, (task,) = await _placed(client, _run(d(-1)))
    await client.post(f"/api/events/{task['event_id']}/complete")
    assert (await client.delete(f"/api/plan-tasks/{task['id']}")).status_code == 204
    row = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert row["status"] == "done"
    assert row["plan_id"] is None
    assert len(await _events_on(client, d(-1))) == 1


async def test_removing_from_a_finished_plan_is_409(client):
    plan = await _plan(client, tasks=[_run(d(-1))])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    await client.patch(f"/api/tasks/{task_id}", json={"status": "done"})
    await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "achieved"})
    assert (await client.delete(f"/api/plan-tasks/{task_id}")).status_code == 409
    assert (await client.patch(f"/api/plan-tasks/{task_id}", json={"title": "x"})).status_code == 409
    assert (await client.patch(f"/api/plan-tasks/{task_id}", json={"result": "1:58"})).status_code == 200


# ----------------------------------------------------------------- retagging


async def test_a_new_category_reaches_open_sessions_but_not_history(client):
    old = await _tag(client, "Health", "#B9C7B2")
    new = await _tag(client, "Fitness")
    plan, (done, ahead) = await _placed(client, _run(d(-1)), _run(d(3), title="Tempo"), tag_ids=[old])
    await client.post(f"/api/events/{done['event_id']}/complete")

    response = await client.patch(f"/api/plans/{plan['id']}", json={"tag_ids": [new]})
    assert response.status_code == 200, response.text

    assert (await client.get(f"/api/tasks/{ahead['id']}")).json()["tag_ids"] == [new]
    assert (await _event(client, ahead["event_id"]))["tag_ids"] == [new]
    assert (await client.get(f"/api/tasks/{done['id']}")).json()["tag_ids"] == [old]
    assert (await _event(client, done["event_id"]))["tag_ids"] == [old]

    # Sessions added afterwards carry the new category.
    added = (await client.post(f"/api/plans/{plan['id']}/tasks", json=_run(d(5), title="Long"))).json()[0]
    assert (await client.get(f"/api/tasks/{added['id']}")).json()["tag_ids"] == [new]


async def test_a_category_set_after_adding_sessions_reaches_them(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    tag_id = await _tag(client)
    await client.patch(f"/api/plans/{plan['id']}", json={"tag_ids": [tag_id]})
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    assert (await client.get(f"/api/tasks/{task_id}")).json()["tag_ids"] == [tag_id]


# ------------------------------------------------- a card dragged elsewhere


async def _drag(client, event_id: int, day: str, start="08:15", end="09:15"):
    response = await client.patch(
        f"/api/events/{event_id}", json={"start_at": f"{day}T{start}:00", "end_at": f"{day}T{end}:00"}
    )
    assert response.status_code == 200, response.text


async def test_a_dragged_card_can_be_moved_back_to_its_planned_day(client):
    _, (task,) = await _placed(client, _run(d(5)))
    await _drag(client, task["event_id"], d(3))
    response = await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(5)})
    assert response.status_code == 200, response.text
    card = await _event(client, task["event_id"])
    assert card["start_at"] == f"{d(5)}T08:15:00"
    assert response.json()["effective_day"] == d(5)


async def test_a_dragged_cards_time_can_be_set_back(client):
    _, (task,) = await _placed(client, _run(d(5)))
    await _drag(client, task["event_id"], d(5), "10:00", "11:00")
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": "08:15"})
    card = await _event(client, task["event_id"])
    assert card["start_at"] == f"{d(5)}T08:15:00"
    assert card["end_at"] == f"{d(5)}T09:15:00"


async def test_a_resized_cards_length_can_be_set_back(client):
    _, (task,) = await _placed(client, _run(d(5)))
    await _drag(client, task["event_id"], d(5), "08:15", "10:15")
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"minutes": 60})
    card = await _event(client, task["event_id"])
    assert card["end_at"] == f"{d(5)}T09:15:00"


async def test_skip_then_unskip_keeps_the_day_the_card_was_dragged_to(client):
    _, (task,) = await _placed(client, _run(d(5)))
    await _drag(client, task["event_id"], d(3))
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": True})
    back = (await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": False})).json()
    assert back["day"] == d(3)
    assert back["effective_day"] == d(3)
