"""Plan tasks on the calendar and the to-do list: adding, editing, skipping,
removing and recategorizing them, and starting the plan.

A plan task is a task. Its day is its planned date and its due date at once, so
it is on the calendar from the moment it has one. Dates are relative to the real
today, because "before today" decides missed.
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


async def _task(client, task_id: int) -> dict:
    return (await client.get(f"/api/tasks/{task_id}")).json()


def _run(day: str, title="Easy run 8 km", **over) -> dict:
    task = {"day": day, "title": title, "time": "08:15", "minutes": 60}
    task.update(over)
    return task


async def _one(client, *tasks, **plan_over) -> tuple[dict, list[dict]]:
    plan = await _plan(client, tasks=list(tasks), **plan_over)
    return plan, (await _detail(client, plan["id"]))["tasks"]


def _monday(day: str) -> str:
    value = date.fromisoformat(day)
    return (value - timedelta(days=value.weekday())).isoformat()


# ------------------------------------------------------------- a new task


async def test_a_new_task_is_on_the_calendar_at_once(client):
    _, (task,) = await _one(client, _run(d(3)))
    assert (task["day"], task["time"], task["minutes"]) == (d(3), "08:15:00", 60)
    assert task["state"] == "planned"
    assert (task["start"], task["end"]) == (f"{d(3)}T08:15:00", f"{d(3)}T09:15:00")
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"], row["est_minutes"]) == (
        d(3), d(3), "08:15:00", 60,
    )
    week = (await client.get(f"/api/weeks/{_monday(d(3))}")).json()
    assert task["id"] in {t["id"] for t in week["tasks"]}


async def test_an_untimed_task_sits_at_the_top_of_its_day(client):
    _, (task,) = await _one(client, _run(d(2), time=None))
    assert (task["time"], task["start"], task["end"]) == (None, None, None)
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"]) == (d(2), d(2), None)


async def test_a_time_without_a_length_runs_the_calendars_default(client):
    _, (task,) = await _one(client, _run(d(2), minutes=None))
    assert task["end"] == f"{d(2)}T08:45:00"


async def test_adding_tasks_to_a_running_plan_puts_them_on_the_calendar(client):
    plan = await _plan(client)
    added = await client.post(f"/api/plans/{plan['id']}/tasks", json=_run(d(4), title="Tempo"))
    assert added.status_code == 201, added.text
    row = await _task(client, added.json()[0]["id"])
    assert (row["planned_date"], row["due_date"]) == (d(4), d(4))


# ------------------------------------------------------------------ starting


async def test_start_makes_a_draft_active_and_past_tasks_missed(client):
    plan, (task,) = await _one(client, _run(d(-2)))
    assert task["state"] == "planned"  # a draft never misses

    response = await client.post(f"/api/plans/{plan['id']}/start")
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"
    assert detail["tasks"][0]["state"] == "missed"
    assert detail["progress"]["missed"] == 1


async def test_only_a_draft_can_be_started(client):
    plan = await _plan(client)
    assert (await client.post(f"/api/plans/{plan['id']}/start")).status_code == 200
    assert (await client.post(f"/api/plans/{plan['id']}/start")).status_code == 409
    done = await _plan(client, status="done", outcome="achieved")
    assert (await client.post(f"/api/plans/{done['id']}/start")).status_code == 409


async def test_schedule_is_gone(client):
    plan = await _plan(client, tasks=[_run(d(2))])
    assert (await client.post(f"/api/plans/{plan['id']}/schedule", json={})).status_code in (404, 405)


# --------------------------------------------------------------- editing


async def test_a_new_day_moves_when_and_due_together_and_keeps_the_time(client):
    _, (task,) = await _one(client, _run(d(3)))
    response = await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(5)})
    assert response.status_code == 200, response.text
    assert response.json()["start"] == f"{d(5)}T08:15:00"
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"]) == (d(5), d(5), "08:15:00")


async def test_a_new_time_is_the_tasks_planned_time(client):
    _, (task,) = await _one(client, _run(d(3)))
    body = (await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": "07:30"})).json()
    assert body["time"] == "07:30:00"
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["planned_time"]) == (d(3), "07:30:00")


async def test_clearing_the_time_moves_it_to_the_top_of_its_day(client):
    _, (task,) = await _one(client, _run(d(3)))
    body = (await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": None})).json()
    assert (body["day"], body["time"], body["start"]) == (d(3), None, None)
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["planned_time"]) == (d(3), None)


async def test_new_minutes_change_the_slot_length(client):
    _, (task,) = await _one(client, _run(d(3)))
    body = (await client.patch(f"/api/plan-tasks/{task['id']}", json={"minutes": 90})).json()
    assert body["end"] == f"{d(3)}T09:45:00"
    assert (await _task(client, task["id"]))["est_minutes"] == 90


async def test_clearing_the_day_clears_when_due_and_time(client):
    plan, (task,) = await _one(client, _run(d(3)))
    response = await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": None})
    assert response.status_code == 200, response.text
    assert (response.json()["day"], response.json()["time"]) == (None, None)
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"]) == (None, None, None)
    # Undated, it is never missed.
    await client.post(f"/api/plans/{plan['id']}/start")
    assert (await _detail(client, plan["id"]))["tasks"][0]["state"] == "planned"


async def test_a_time_needs_a_day(client):
    _, (task,) = await _one(client, _run(d(3), time=None))
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": None})
    assert (await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": "07:00"})).status_code == 422
    both = await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(4), "time": "07:00"})
    assert both.status_code == 200, both.text
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"]) == (d(4), d(4), "07:00:00")


async def test_a_task_left_with_only_a_due_date_reads_that_day(client):
    # Taken off the calendar on the Tasks page, then given a deadline there.
    _, (task,) = await _one(client, _run(d(3), time=None))
    await client.patch(f"/api/tasks/{task['id']}", json={"planned_date": None})
    await client.patch(f"/api/tasks/{task['id']}", json={"due_date": d(6)})
    plan_id = task["plan_id"]
    assert (await _detail(client, plan_id))["tasks"][0]["day"] == d(6)
    # A time from the plan puts it back on the calendar on that day.
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": "18:00"})
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"]) == (d(6), d(6), "18:00:00")


async def test_a_task_moved_on_the_calendar_reads_where_it_is(client):
    plan, (task,) = await _one(client, _run(d(5)))
    await client.patch(f"/api/tasks/{task['id']}", json={"planned_date": d(3), "planned_time": "10:00"})
    seen = (await _detail(client, plan["id"]))["tasks"][0]
    assert (seen["day"], seen["time"]) == (d(3), "10:00:00")
    assert (await _task(client, task["id"]))["due_date"] == d(3)
    # A time edit keeps the day it was moved to; the day can be set back.
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"time": "08:15"})
    assert (await _task(client, task["id"]))["planned_date"] == d(3)
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(5)})
    row = await _task(client, task["id"])
    assert (row["planned_date"], row["due_date"], row["planned_time"]) == (d(5), d(5), "08:15:00")


async def test_a_new_title_and_notes_are_the_tasks(client):
    _, (task,) = await _one(client, _run(d(3)))
    await client.patch(f"/api/plan-tasks/{task['id']}", json={"title": "Recovery run", "notes": "Easy"})
    row = await _task(client, task["id"])
    assert (row["name"], row["notes"]) == ("Recovery run", "Easy")


async def test_result_is_no_longer_a_field(client):
    _, (task,) = await _one(client, _run(d(3)))
    assert "result" not in task
    body = (await client.patch(f"/api/plan-tasks/{task['id']}", json={"result": "52:10"})).json()
    assert "result" not in body


async def test_a_done_task_keeps_its_day_and_cannot_be_skipped(client):
    _, (task,) = await _one(client, _run(d(-1)))
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    assert (await client.patch(f"/api/plan-tasks/{task['id']}", json={"day": d(2)})).status_code == 422
    assert (await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": True})).status_code == 422
    renamed = await client.patch(f"/api/plan-tasks/{task['id']}", json={"title": "Long run"})
    assert renamed.status_code == 200


# ----------------------------------------------------------------- skipping


async def test_skip_takes_it_off_the_calendar_and_unskip_puts_it_back(client):
    _, (task,) = await _one(client, _run(d(3)))
    skipped = await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": True})
    assert skipped.status_code == 200, skipped.text
    assert skipped.json()["state"] == "skipped"
    assert (await _task(client, task["id"]))["status"] == "archived"

    back = (await client.patch(f"/api/plan-tasks/{task['id']}", json={"skipped": False})).json()
    assert (back["state"], back["day"]) == ("planned", d(3))
    assert (await _task(client, task["id"]))["status"] == "todo"


async def test_archiving_on_the_tasks_page_is_skipping(client):
    plan, (task,) = await _one(client, _run(d(3)))
    await client.delete(f"/api/tasks/{task['id']}")
    assert (await _detail(client, plan["id"]))["tasks"][0]["state"] == "skipped"


# ----------------------------------------------------------------- removing


async def test_removing_an_open_task_archives_and_detaches_it(client):
    plan, (task,) = await _one(client, _run(d(3)))
    assert (await client.delete(f"/api/plan-tasks/{task['id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["tasks"] == []
    row = await _task(client, task["id"])
    assert (row["status"], row["plan_id"]) == ("archived", None)


async def test_removing_a_done_task_keeps_it_done(client):
    _, (task,) = await _one(client, _run(d(-1)))
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    assert (await client.delete(f"/api/plan-tasks/{task['id']}")).status_code == 204
    row = await _task(client, task["id"])
    assert (row["status"], row["plan_id"], row["planned_date"]) == ("done", None, d(-1))


async def test_a_finished_plans_tasks_are_fixed(client):
    plan, (task,) = await _one(client, _run(d(-1)))
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "done"})
    await client.post(f"/api/plans/{plan['id']}/finish", json={"outcome": "achieved"})
    assert (await client.delete(f"/api/plan-tasks/{task['id']}")).status_code == 409
    assert (await client.patch(f"/api/plan-tasks/{task['id']}", json={"title": "x"})).status_code == 409
    # Sending what it already shows changes nothing, so it is not refused.
    same = await client.patch(f"/api/plan-tasks/{task['id']}", json={"title": task["title"]})
    assert same.status_code == 200


# ----------------------------------------------------------------- retagging


async def test_a_new_category_reaches_open_tasks_but_not_history(client):
    old = await _tag(client, "Health", "#B9C7B2")
    new = await _tag(client, "Fitness")
    plan, (done, ahead) = await _one(client, _run(d(-1)), _run(d(3), title="Tempo"), tag_ids=[old])
    await client.patch(f"/api/tasks/{done['id']}", json={"status": "done"})

    response = await client.patch(f"/api/plans/{plan['id']}", json={"tag_ids": [new]})
    assert response.status_code == 200, response.text
    assert (await _task(client, ahead["id"]))["tag_ids"] == [new]
    assert (await _task(client, done["id"]))["tag_ids"] == [old]

    added = (await client.post(f"/api/plans/{plan['id']}/tasks", json=_run(d(5), title="Long"))).json()[0]
    assert (await _task(client, added["id"]))["tag_ids"] == [new]


async def test_a_category_set_after_adding_tasks_reaches_them(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    tag_id = await _tag(client)
    await client.patch(f"/api/plans/{plan['id']}", json={"tag_ids": [tag_id]})
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    assert (await _task(client, task_id))["tag_ids"] == [tag_id]


# ------------------------------------------------------- missed and ordering


async def test_a_missed_task_stays_on_its_own_week(client):
    plan, (task,) = await _one(client, _run(d(-8)))
    await client.post(f"/api/plans/{plan['id']}/start")
    week = (await client.get(f"/api/weeks/{_monday(d(-8))}")).json()
    assert task["id"] in {t["id"] for t in week["tasks"]}


async def test_tasks_come_back_in_day_then_time_order(client):
    plan = await _plan(
        client,
        tasks=[
            _run(d(5), title="later"),
            _run(d(2), title="sooner, untimed", time=None),
            _run(d(2), title="sooner", time="06:00"),
        ],
    )
    titles = [t["title"] for t in (await _detail(client, plan["id"]))["tasks"]]
    assert titles == ["sooner", "sooner, untimed", "later"]
