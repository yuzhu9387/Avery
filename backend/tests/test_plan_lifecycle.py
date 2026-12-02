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


async def _task(client, task_id: int) -> dict:
    return (await client.get(f"/api/tasks/{task_id}")).json()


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
    sessions = {t["title"]: t for t in placed.json()["tasks"]}
    await client.patch(f"/api/tasks/{sessions['done']['id']}", json={"status": "done"})
    await client.patch(f"/api/plan-tasks/{sessions['skipped']['id']}", json={"skipped": True})
    return plan, sessions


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
    plan, sessions = await _running_plan(client)
    response = await _finish(client, plan)
    assert response.status_code == 200, response.text
    detail = response.json()
    assert (detail["status"], detail["outcome"], detail["closed_on"]) == ("done", "achieved", d(0))
    assert (detail["criteria"][0]["result"], detail["criteria"][0]["actual"]) == ("met", "1:58")
    assert detail["retro"] == "Start earlier next time."

    final = detail["final"]
    assert (final["done"], final["missed"], final["skipped"], final["total"]) == (1, 1, 1, 3)
    assert final["skipped_ids"] == [sessions["skipped"]["id"]]
    assert sorted(final["released_ids"]) == sorted([sessions["missed"]["id"], sessions["ahead"]["id"]])

    # Released: archived, so off the to-do list and the calendar.
    for name in ("missed", "ahead"):
        assert (await _task(client, sessions[name]["id"]))["status"] == "archived"
    assert all(not t["on_calendar"] for t in detail["tasks"] if t["title"] != "done")
    # The session that happened is untouched.
    done = await _task(client, sessions["done"]["id"])
    assert (done["status"], done["planned_date"]) == ("done", d(-3))


async def test_a_finished_plan_still_tells_skipped_from_missed(client):
    plan, _ = await _running_plan(client)
    await _finish(client, plan)
    states = {t["title"]: t["state"] for t in (await _detail(client, plan["id"]))["tasks"]}
    assert states == {"done": "done", "skipped": "skipped", "missed": "missed", "ahead": "planned"}


async def test_a_session_moved_on_the_calendar_is_read_where_it_was_moved(client):
    plan = await _plan(client, tasks=[_run(d(1), "moved back")])
    session = (await client.post(f"/api/plans/{plan['id']}/schedule", json={})).json()["tasks"][0]
    await client.patch(f"/api/tasks/{session['id']}", json={"planned_date": d(-1)})
    assert (await _detail(client, plan["id"]))["tasks"][0]["state"] == "missed"

    finished = (await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "dropped"})).json()
    assert finished["final"]["missed"] == 1
    after = finished["tasks"][0]
    assert (after["state"], after["day"]) == ("missed", d(-1))


async def test_finish_needs_every_criterion_graded_unless_dropped(client):
    plan, _ = await _running_plan(client)
    assert (await _finish(client, plan, criteria=[])).status_code == 422
    assert (await _finish(client, plan, criteria=[], outcome="dropped")).status_code == 200


async def test_finish_refuses_a_future_day_and_a_second_finish(client):
    plan, _ = await _running_plan(client)
    assert (await _finish(client, plan, closed_on=d(2))).status_code == 422
    assert (await _finish(client, plan)).status_code == 200
    assert (await _finish(client, plan)).status_code == 409


# -------------------------------------------------------------------- reopen


async def test_reopen_puts_released_sessions_back_where_they_were(client):
    plan, sessions = await _running_plan(client)
    await _finish(client, plan)
    response = await client.post(f"/api/plans/{plan['id']}/reopen")
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"
    assert detail["outcome"] is None and detail["final"] is None and detail["closed_on"] is None

    for name in ("missed", "ahead"):
        assert (await _task(client, sessions[name]["id"]))["status"] == "todo"
    states = {t["title"]: (t["state"], t["on_calendar"]) for t in detail["tasks"]}
    assert states["ahead"] == ("scheduled", True)
    assert states["missed"] == ("missed", True)
    # What was skipped before the finish stays skipped.
    assert states["skipped"] == ("skipped", False)


async def test_reopen_without_any_placed_session_goes_back_to_draft(client):
    plan = await _plan(client, tasks=[_run(d(3), "ahead")])
    await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "dropped"})
    detail = (await client.post(f"/api/plans/{plan['id']}/reopen")).json()
    assert detail["status"] == "draft"
    assert detail["tasks"][0]["state"] == "planned"


async def test_only_a_finished_plan_can_be_reopened(client):
    plan = await _plan(client)
    assert (await client.post(f"/api/plans/{plan['id']}/reopen")).status_code == 409


# -------------------------------------------------------------------- delete


async def test_delete_keeps_what_happened_and_lets_go_of_the_rest(client):
    plan, sessions = await _running_plan(client)
    response = await client.delete(f"/api/plans/{plan['id']}")
    assert response.status_code == 200, response.text
    # missed and ahead were on the calendar and come off it; skipped already was off.
    assert response.json() == {"off_calendar": 2, "tasks_archived": 2}
    assert (await client.get(f"/api/plans/{plan['id']}")).status_code == 404

    done = await _task(client, sessions["done"]["id"])
    assert (done["status"], done["plan_id"]) == ("done", None)
    for name in ("skipped", "missed", "ahead"):
        task = await _task(client, sessions[name]["id"])
        assert (task["status"], task["plan_id"]) == ("archived", None)


async def test_delete_a_draft_archives_its_todos(client):
    plan = await _plan(client, tasks=[_run(d(3), "a"), _run(d(4), "b")])
    response = await client.delete(f"/api/plans/{plan['id']}")
    assert response.json() == {"off_calendar": 0, "tasks_archived": 2}
    assert (await client.get("/api/tasks")).json() == []
