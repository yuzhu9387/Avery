"""Finish, reopen and delete: what a plan leaves behind on the to-do list and the
calendar, and what a finished plan still remembers."""

from datetime import date, timedelta

TODAY = date.today()


def d(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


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


async def _events_on(client, day: str) -> list[dict]:
    next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    response = await client.get(
        "/api/events", params={"start": f"{day}T00:00:00", "end": f"{next_day}T00:00:00"}
    )
    return [e for e in response.json() if e["start_at"].startswith(day)]


def _run(day: str, title: str) -> dict:
    return {"day": day, "title": title, "time": "07:00", "minutes": 45}


async def _running_plan(client) -> tuple[dict, dict[str, dict]]:
    """Four sessions on the calendar: one done, one skipped, one missed, one ahead."""
    plan = await _plan(
        client,
        criteria=[{"text": "Finish under 2:00"}],
        tasks=[_run(d(-3), "done"), _run(d(-2), "skipped"), _run(d(-1), "missed"), _run(d(4), "ahead")],
    )
    ids = [t["id"] for t in (await _detail(client, plan["id"]))["tasks"]]
    placed = await client.post(f"/api/plans/{plan['id']}/schedule", json={"task_ids": ids})
    tasks = {t["title"]: t for t in placed.json()["tasks"]}
    await client.post(f"/api/events/{tasks['done']['event_id']}/complete")
    await client.patch(f"/api/plan-tasks/{tasks['skipped']['id']}", json={"skipped": True})
    return plan, tasks


async def _finish(client, plan: dict, **over):
    criteria = (await _detail(client, plan["id"]))["criteria"]
    body = {
        "outcome": "achieved",
        "criteria": [{"id": c["id"], "result": "met", "actual": "1:58"} for c in criteria],
        "retro": "Start earlier next time.",
    }
    body.update(over)
    return await client.post(f"/api/plans/{plan['id']}/finish", json=body)


# -------------------------------------------------------------------- finish


async def test_finish_grades_freezes_and_releases(client):
    plan, tasks = await _running_plan(client)
    response = await _finish(client, plan)
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "done"
    assert detail["outcome"] == "achieved"
    assert detail["closed_on"] == d(0)
    assert detail["criteria"][0]["result"] == "met"
    assert detail["criteria"][0]["actual"] == "1:58"
    assert detail["retro"] == "Start earlier next time."

    final = detail["final"]
    assert (final["done"], final["missed"], final["skipped"], final["total"]) == (1, 1, 1, 3)
    assert final["skipped_ids"] == [tasks["skipped"]["id"]]
    assert sorted(final["released_ids"]) == sorted([tasks["missed"]["id"], tasks["ahead"]["id"]])

    # Released: off the calendar and off the to-do list.
    assert await _events_on(client, d(-1)) == []
    assert await _events_on(client, d(4)) == []
    for name in ("missed", "ahead"):
        assert (await client.get(f"/api/tasks/{tasks[name]['id']}")).json()["status"] == "archived"
    # The session that happened is untouched.
    assert (await client.get(f"/api/tasks/{tasks['done']['id']}")).json()["status"] == "done"
    assert len(await _events_on(client, d(-3))) == 1


async def test_a_finished_plan_still_tells_skipped_from_missed(client):
    plan, tasks = await _running_plan(client)
    await _finish(client, plan)
    states = {t["title"]: t["state"] for t in (await _detail(client, plan["id"]))["tasks"]}
    assert states == {"done": "done", "skipped": "skipped", "missed": "missed", "ahead": "planned"}


async def test_finish_needs_every_criterion_graded_unless_dropped(client):
    plan, _ = await _running_plan(client)
    assert (await _finish(client, plan, criteria=[])).status_code == 422
    dropped = await _finish(client, plan, criteria=[], outcome="dropped")
    assert dropped.status_code == 200, dropped.text


async def test_finish_refuses_a_future_day_and_a_second_finish(client):
    plan, _ = await _running_plan(client)
    assert (await _finish(client, plan, closed_on=d(2))).status_code == 422
    assert (await _finish(client, plan)).status_code == 200
    assert (await _finish(client, plan)).status_code == 409


# -------------------------------------------------------------------- reopen


async def test_reopen_brings_released_sessions_back_as_todos(client):
    plan, tasks = await _running_plan(client)
    await _finish(client, plan)
    response = await client.post(f"/api/plans/{plan['id']}/reopen")
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"
    assert detail["outcome"] is None and detail["final"] is None and detail["closed_on"] is None

    for name in ("missed", "ahead"):
        assert (await client.get(f"/api/tasks/{tasks[name]['id']}")).json()["status"] == "todo"
    # What was skipped before the finish stays skipped.
    states = {t["title"]: t["state"] for t in detail["tasks"]}
    assert states["skipped"] == "skipped"
    assert states["ahead"] == "planned"

    # Put on calendar places the one still ahead again.
    placed = (await client.post(f"/api/plans/{plan['id']}/schedule", json={})).json()
    assert {t["title"]: t["state"] for t in placed["tasks"]}["ahead"] == "scheduled"


async def test_reopen_without_any_card_goes_back_to_draft(client):
    plan = await _plan(client, tasks=[_run(d(3), "ahead")])
    await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "dropped"})
    detail = (await client.post(f"/api/plans/{plan['id']}/reopen")).json()
    assert detail["status"] == "draft"


async def test_only_a_finished_plan_can_be_reopened(client):
    plan = await _plan(client)
    assert (await client.post(f"/api/plans/{plan['id']}/reopen")).status_code == 409


# -------------------------------------------------------------------- delete


async def test_delete_keeps_what_happened_and_lets_go_of_the_rest(client):
    plan, tasks = await _running_plan(client)
    response = await client.delete(f"/api/plans/{plan['id']}")
    assert response.status_code == 200, response.text
    assert response.json() == {"cards_removed": 2, "tasks_archived": 2}
    assert (await client.get(f"/api/plans/{plan['id']}")).status_code == 404

    done = (await client.get(f"/api/tasks/{tasks['done']['id']}")).json()
    assert done["status"] == "done"
    assert done["plan_id"] is None
    assert len(await _events_on(client, d(-3))) == 1
    for name in ("skipped", "missed", "ahead"):
        row = (await client.get(f"/api/tasks/{tasks[name]['id']}")).json()
        assert row["status"] == "archived"
        assert row["plan_id"] is None
    assert await _events_on(client, d(4)) == []


async def test_delete_a_draft_archives_its_todos(client):
    plan = await _plan(client, tasks=[_run(d(3), "a"), _run(d(4), "b")])
    response = await client.delete(f"/api/plans/{plan['id']}")
    assert response.json() == {"cards_removed": 0, "tasks_archived": 2}
    assert (await client.get("/api/tasks")).json() == []


async def test_a_finished_plan_reads_a_dragged_session_where_it_was(client):
    plan = await _plan(client, tasks=[_run(d(1), "dragged back")])
    task = (await _detail(client, plan["id"]))["tasks"][0]
    placed = (await client.post(f"/api/plans/{plan['id']}/schedule", json={})).json()["tasks"][0]
    await client.patch(
        f"/api/events/{placed['event_id']}",
        json={"start_at": f"{d(-1)}T07:00:00", "end_at": f"{d(-1)}T07:45:00"},
    )
    before = (await _detail(client, plan["id"]))["tasks"][0]
    assert before["state"] == "missed"

    finished = (await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "dropped"})).json()
    assert finished["final"]["missed"] == 1
    after = finished["tasks"][0]
    assert after["id"] == task["id"]
    assert after["state"] == "missed"
    assert after["effective_day"] == d(-1)


async def test_finish_takes_cards_of_sessions_archived_elsewhere_off_the_calendar(client):
    plan = await _plan(client, tasks=[_run(d(4), "archived on the Tasks page")])
    placed = (await client.post(f"/api/plans/{plan['id']}/schedule", json={})).json()["tasks"][0]
    await client.delete(f"/api/tasks/{placed['id']}")
    assert len(await _events_on(client, d(4))) == 1  # archiving alone leaves the card

    await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "dropped"})
    assert await _events_on(client, d(4)) == []
    states = {t["title"]: t["state"] for t in (await _detail(client, plan["id"]))["tasks"]}
    assert states == {"archived on the Tasks page": "skipped"}
