"""Bringing existing to-dos into a plan (link) and letting them go (unlink)."""

from datetime import date, timedelta

TODAY = date.today()


def d(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def _tag(client, name: str) -> int:
    return (await client.post("/api/tags", json={"name": name, "color": "#8FA8A2"})).json()["id"]


async def _task(client, **body) -> dict:
    response = await client.post("/api/tasks", json={"name": "Run", **body})
    assert response.status_code == 201, response.text
    return response.json()


async def _plan(client, **body) -> dict:
    response = await client.post("/api/plans", json={"title": "Half marathon", **body})
    assert response.status_code == 201, response.text
    return response.json()


async def test_link_brings_existing_tasks_in_as_they_are(client):
    fit, race = await _tag(client, "Fitness"), await _tag(client, "Race")
    plan = await _plan(client, tag_ids=[fit, race], start_date=d(-7), end_date=d(30))
    done = await _task(client, name="W01 run", planned_date=d(-2), due_date=d(-2), tag_ids=[fit])
    await client.patch(f"/api/tasks/{done['id']}", json={"status": "done"})
    timed = await _task(client, name="W02 run", planned_date=d(3), planned_time="08:15:00", est_minutes=40,
                        due_date=d(5), tag_ids=[fit])
    due_only = await _task(client, name="W02 strength", due_date=d(4))

    response = await client.post(f"/api/plans/{plan['id']}/tasks/link",
                                 json={"task_ids": [done["id"], timed["id"], due_only["id"]]})
    assert response.status_code == 200, response.text
    by_title = {t["title"]: t for t in response.json()}
    assert set(by_title) == {"W01 run", "W02 run", "W02 strength"}
    assert by_title["W01 run"]["state"] == "done"

    tasks = {t["id"]: t for t in (await client.get("/api/tasks")).json()}
    # Done: history kept, category untouched.
    assert tasks[done["id"]]["plan_id"] == plan["id"]
    assert tasks[done["id"]]["status"] == "done"
    assert tasks[done["id"]]["tag_ids"] == [fit]
    # Open with a planned date: keeps day, time and length; Due follows When; plan's category.
    assert tasks[timed["id"]]["planned_date"] == d(3)
    assert tasks[timed["id"]]["planned_time"] == "08:15:00"
    assert tasks[timed["id"]]["est_minutes"] == 40
    assert tasks[timed["id"]]["due_date"] == d(3)
    assert tasks[timed["id"]]["tag_ids"] == [fit, race]
    # Open with only a due date: that day becomes its When too, so it is on the calendar.
    assert tasks[due_only["id"]]["planned_date"] == d(4)
    assert tasks[due_only["id"]]["due_date"] == d(4)

    detail = (await client.get(f"/api/plans/{plan['id']}")).json()
    assert {t["id"] for t in detail["tasks"]} == {done["id"], timed["id"], due_only["id"]}
    assert detail["progress"]["done"] == 1


async def test_link_again_is_harmless_and_unlink_lets_go_without_touching_the_task(client):
    plan = await _plan(client)
    task = await _task(client, planned_date=d(1), due_date=d(1))
    url = f"/api/plans/{plan['id']}/tasks"
    assert (await client.post(f"{url}/link", json={"task_ids": [task["id"], task["id"]]})).status_code == 200
    assert (await client.post(f"{url}/link", json={"task_ids": [task["id"]]})).status_code == 200

    response = await client.post(f"{url}/unlink", json={"task_ids": [task["id"]]})
    assert response.status_code == 200, response.text
    assert response.json() == {"unlinked": [task["id"]]}
    after = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert after["plan_id"] is None
    assert after["status"] == "todo"
    assert after["planned_date"] == d(1)
    assert (await client.get(f"/api/plans/{plan['id']}")).json()["tasks"] == []


async def test_link_refuses_unknown_tasks_and_tasks_of_another_plan(client):
    first, second = await _plan(client), await _plan(client, title="Other")
    task = await _task(client, planned_date=d(1))
    await client.post(f"/api/plans/{first['id']}/tasks/link", json={"task_ids": [task["id"]]})

    response = await client.post(f"/api/plans/{second['id']}/tasks/link", json={"task_ids": [task["id"]]})
    assert response.status_code == 409
    assert str(task["id"]) in response.json()["detail"]

    response = await client.post(f"/api/plans/{second['id']}/tasks/link", json={"task_ids": [999999]})
    assert response.status_code == 404
    # Nothing was half-applied.
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["plan_id"] == first["id"]

    response = await client.post(f"/api/plans/{second['id']}/tasks/unlink", json={"task_ids": [task["id"]]})
    assert response.status_code == 404


async def test_link_needs_at_least_one_task_and_an_open_plan(client):
    plan = await _plan(client)
    assert (await client.post(f"/api/plans/{plan['id']}/tasks/link", json={"task_ids": []})).status_code == 422
    done = await _plan(client, title="Done one", status="done", outcome="achieved")
    task = await _task(client)
    response = await client.post(f"/api/plans/{done['id']}/tasks/link", json={"task_ids": [task["id"]]})
    assert response.status_code == 409


async def test_link_is_per_user(client, make_client):
    other = make_client()
    signup = await other.post("/api/auth/signup", json={"email": "other@example.com", "password": "password123", "name": "Other"})
    assert signup.status_code == 201, signup.text
    plan = await _plan(client)
    theirs = await _task(other, name="Not yours")
    response = await client.post(f"/api/plans/{plan['id']}/tasks/link", json={"task_ids": [theirs["id"]]})
    assert response.status_code == 404
