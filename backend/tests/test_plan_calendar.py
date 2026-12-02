"""Plan sessions on the calendar: Put on calendar, and editing, skipping,
removing and recategorizing sessions afterwards.

A session is a task; it is on the calendar when it has a planned date. Dates are
relative to the real today, because "before today" decides missed and what Put
on calendar places by default.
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


async def _task(client, task_id: int) -> dict:
    return (await client.get(f"/api/tasks/{task_id}")).json()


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


# ------------------------------------------------------------- a draft session


async def test_a_draft_session_is_a_todo_but_not_on_the_calendar(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    session = (await _detail(client, plan["id"]))["tasks"][0]
    assert (session["day"], session["time"], session["minutes"]) == (d(3), "08:15:00", 60)
    assert session["on_calendar"] is False
    assert session["state"] == "planned"
    task = await _task(client, session["id"])
    assert task["due_date"] == d(3)
    assert task["planned_date"] is None
    assert task["planned_time"] is None


# ------------------------------------------------------------------ schedule


async def test_schedule_gives_the_task_its_planned_date_and_time(client):
    plan = await _plan(client, tasks=[_run(d(14), notes="Conversational")])
    response = await _schedule(client, plan["id"])
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "active"
    session = detail["tasks"][0]
    assert session["state"] == "scheduled"
    assert session["on_calendar"] is True
    assert (session["effective_start"], session["effective_end"]) == (
        f"{d(14)}T08:15:00",
        f"{d(14)}T09:15:00",
    )
    task = await _task(client, session["id"])
    assert (task["planned_date"], task["planned_time"], task["est_minutes"]) == (d(14), "08:15:00", 60)


async def test_schedule_is_idempotent(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    await _schedule(client, plan["id"])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    await client.patch(f"/api/tasks/{task_id}", json={"planned_time": "10:00"})
    await _schedule(client, plan["id"])
    assert (await _task(client, task_id))["planned_time"] == "10:00:00"


async def test_without_a_list_past_sessions_stay_off(client):
    plan = await _plan(client, tasks=[_run(d(-2)), _run(d(2), title="Tempo")])
    detail = (await _schedule(client, plan["id"])).json()
    states = {t["title"]: (t["state"], t["on_calendar"]) for t in detail["tasks"]}
    assert states == {"Easy run 8 km": ("missed", False), "Tempo": ("scheduled", True)}


async def test_with_a_list_exactly_those_are_placed_past_ones_too(client):
    plan = await _plan(client, tasks=[_run(d(-2)), _run(d(2), title="Tempo"), _run(d(4), title="Long")])
    past, tempo, long = (t["id"] for t in (await _detail(client, plan["id"]))["tasks"])
    detail = (await _schedule(client, plan["id"], task_ids=[past, long])).json()
    placed = {t["id"]: t["on_calendar"] for t in detail["tasks"]}
    assert placed == {past: True, tempo: False, long: True}


async def test_a_task_in_another_plan_is_refused(client):
    plan = await _plan(client, tasks=[_run(d(2))])
    other = await _plan(client, tasks=[_run(d(2))])
    foreign = (await _detail(client, other["id"]))["tasks"][0]["id"]
    assert (await _schedule(client, plan["id"], task_ids=[foreign])).status_code == 422


async def test_an_untimed_session_goes_to_the_top_of_its_day(client):
    plan = await _plan(client, tasks=[_run(d(2), time=None)])
    detail = (await _schedule(client, plan["id"])).json()
    session = detail["tasks"][0]
    assert session["on_calendar"] is True
    assert session["time"] is None
    task = await _task(client, session["id"])
    assert (task["planned_date"], task["planned_time"]) == (d(2), None)


async def test_defaults_fill_what_a_session_lacks_and_are_saved(client):
    plan = await _plan(client, tasks=[_run(d(2), time=None, minutes=None), _run(d(3), title="Tempo")])
    detail = (await _schedule(client, plan["id"], default_start_time="06:30", default_minutes=45)).json()
    assert (detail["default_start_time"], detail["default_minutes"]) == ("06:30:00", 45)
    by_title = {t["title"]: t for t in detail["tasks"]}
    untimed = await _task(client, by_title["Easy run 8 km"]["id"])
    assert (untimed["planned_time"], untimed["est_minutes"]) == ("06:30:00", 45)
    own = await _task(client, by_title["Tempo"]["id"])
    assert (own["planned_time"], own["est_minutes"]) == ("08:15:00", 60)


async def test_skipped_done_and_placed_sessions_are_left_alone(client):
    plan = await _plan(client, tasks=[_run(d(2)), _run(d(3), title="Tempo"), _run(d(4), title="Long")])
    a, b, c = (await _detail(client, plan["id"]))["tasks"]
    await client.patch(f"/api/plan-tasks/{a['id']}", json={"skipped": True})
    await client.patch(f"/api/tasks/{b['id']}", json={"status": "done"})
    detail = (await _schedule(client, plan["id"])).json()
    states = {t["id"]: t["state"] for t in detail["tasks"]}
    assert states == {a["id"]: "skipped", b["id"]: "done", c["id"]: "scheduled"}
    assert (await _task(client, a["id"]))["planned_date"] is None
    assert (await _task(client, b["id"]))["planned_date"] is None


async def test_schedule_on_a_finished_plan_is_409(client):
    plan = await _plan(client, status="done", outcome="achieved")
    assert (await _schedule(client, plan["id"])).status_code == 409


# --------------------------------------------------------------- editing


async def test_a_new_day_moves_a_placed_session_and_keeps_its_time(client):
    _, (session,) = await _placed(client, _run(d(3)))
    response = await client.patch(f"/api/plan-tasks/{session['id']}", json={"day": d(5)})
    assert response.status_code == 200, response.text
    assert response.json()["effective_start"] == f"{d(5)}T08:15:00"
    task = await _task(client, session["id"])
    assert (task["planned_date"], task["due_date"], task["planned_time"]) == (d(5), None, "08:15:00")


async def test_a_new_day_on_a_draft_session_keeps_it_off_the_calendar(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    session = (await _detail(client, plan["id"]))["tasks"][0]
    body = (await client.patch(f"/api/plan-tasks/{session['id']}", json={"day": d(6)})).json()
    assert (body["day"], body["on_calendar"]) == (d(6), False)
    task = await _task(client, session["id"])
    assert (task["due_date"], task["planned_date"]) == (d(6), None)


async def test_a_draft_sessions_time_waits_on_the_plan(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    session = (await _detail(client, plan["id"]))["tasks"][0]
    body = (await client.patch(f"/api/plan-tasks/{session['id']}", json={"time": "07:30"})).json()
    assert body["time"] == "07:30:00"
    assert (await _task(client, session["id"]))["planned_time"] is None
    await _schedule(client, plan["id"])
    assert (await _task(client, session["id"]))["planned_time"] == "07:30:00"


async def test_a_session_moved_on_the_calendar_reads_where_it_is(client):
    _, (session,) = await _placed(client, _run(d(5)))
    await client.patch(f"/api/tasks/{session['id']}", json={"planned_date": d(3), "planned_time": "10:00"})
    seen = (await _detail(client, session["plan_id"]))["tasks"][0]
    assert (seen["day"], seen["time"]) == (d(3), "10:00:00")
    # A time edit keeps the day it was moved to; the day can be set back.
    await client.patch(f"/api/plan-tasks/{session['id']}", json={"time": "08:15"})
    assert (await _task(client, session["id"]))["planned_date"] == d(3)
    await client.patch(f"/api/plan-tasks/{session['id']}", json={"day": d(5)})
    task = await _task(client, session["id"])
    assert (task["planned_date"], task["planned_time"]) == (d(5), "08:15:00")


async def test_new_minutes_change_the_slot_length(client):
    _, (session,) = await _placed(client, _run(d(3)))
    body = (await client.patch(f"/api/plan-tasks/{session['id']}", json={"minutes": 90})).json()
    assert body["effective_end"] == f"{d(3)}T09:45:00"
    assert (await _task(client, session["id"]))["est_minutes"] == 90


async def test_clearing_a_placed_time_moves_it_to_the_top_of_its_day(client):
    _, (session,) = await _placed(client, _run(d(3)))
    body = (await client.patch(f"/api/plan-tasks/{session['id']}", json={"time": None})).json()
    assert (body["time"], body["on_calendar"]) == (None, True)
    task = await _task(client, session["id"])
    assert (task["planned_date"], task["planned_time"]) == (d(3), None)


async def test_a_new_title_is_the_tasks(client):
    _, (session,) = await _placed(client, _run(d(3)))
    await client.patch(f"/api/plan-tasks/{session['id']}", json={"title": "Recovery run"})
    assert (await _task(client, session["id"]))["name"] == "Recovery run"


async def test_a_done_session_keeps_its_time_and_cannot_be_skipped(client):
    _, (session,) = await _placed(client, _run(d(-1)))
    await client.patch(f"/api/tasks/{session['id']}", json={"status": "done"})
    assert (await client.patch(f"/api/plan-tasks/{session['id']}", json={"day": d(2)})).status_code == 422
    assert (await client.patch(f"/api/plan-tasks/{session['id']}", json={"skipped": True})).status_code == 422
    result = await client.patch(f"/api/plan-tasks/{session['id']}", json={"result": "52:10"})
    assert result.status_code == 200
    assert result.json()["result"] == "52:10"


# ----------------------------------------------------------------- skipping


async def test_skip_takes_it_off_the_calendar_and_unskip_puts_it_back(client):
    _, (session,) = await _placed(client, _run(d(3)))
    skipped = await client.patch(f"/api/plan-tasks/{session['id']}", json={"skipped": True})
    assert skipped.status_code == 200, skipped.text
    assert (skipped.json()["state"], skipped.json()["on_calendar"]) == ("skipped", False)
    assert (await _task(client, session["id"]))["status"] == "archived"

    back = (await client.patch(f"/api/plan-tasks/{session['id']}", json={"skipped": False})).json()
    assert (back["state"], back["on_calendar"], back["day"]) == ("scheduled", True, d(3))
    assert (await _task(client, session["id"]))["status"] == "todo"


async def test_archiving_on_the_tasks_page_is_skipping(client):
    plan, (session,) = await _placed(client, _run(d(3)))
    await client.delete(f"/api/tasks/{session['id']}")
    seen = (await _detail(client, plan["id"]))["tasks"][0]
    assert (seen["state"], seen["on_calendar"]) == ("skipped", False)


# ----------------------------------------------------------------- removing


async def test_removing_an_open_session_archives_and_detaches_it(client):
    plan, (session,) = await _placed(client, _run(d(3)))
    assert (await client.delete(f"/api/plan-tasks/{session['id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["tasks"] == []
    task = await _task(client, session["id"])
    assert (task["status"], task["plan_id"]) == ("archived", None)


async def test_removing_a_done_session_keeps_it_done(client):
    plan, (session,) = await _placed(client, _run(d(-1)))
    await client.patch(f"/api/tasks/{session['id']}", json={"status": "done"})
    assert (await client.delete(f"/api/plan-tasks/{session['id']}")).status_code == 204
    task = await _task(client, session["id"])
    assert (task["status"], task["plan_id"], task["planned_date"]) == ("done", None, d(-1))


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
    await client.patch(f"/api/tasks/{done['id']}", json={"status": "done"})

    response = await client.patch(f"/api/plans/{plan['id']}", json={"tag_ids": [new]})
    assert response.status_code == 200, response.text
    assert (await _task(client, ahead["id"]))["tag_ids"] == [new]
    assert (await _task(client, done["id"]))["tag_ids"] == [old]

    added = (await client.post(f"/api/plans/{plan['id']}/tasks", json=_run(d(5), title="Long"))).json()[0]
    assert (await _task(client, added["id"]))["tag_ids"] == [new]


async def test_a_category_set_after_adding_sessions_reaches_them(client):
    plan = await _plan(client, tasks=[_run(d(3))])
    tag_id = await _tag(client)
    await client.patch(f"/api/plans/{plan['id']}", json={"tag_ids": [tag_id]})
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    assert (await _task(client, task_id))["tag_ids"] == [tag_id]


# ------------------------------------- moved, un-placed and missed sessions


def _monday(day: str) -> str:
    value = date.fromisoformat(day)
    return (value - timedelta(days=value.weekday())).isoformat()


async def test_a_placed_session_has_no_stale_due_date_when_moved_on_the_calendar(client):
    _, (session,) = await _placed(client, _run(d(3)))
    await client.patch(f"/api/tasks/{session['id']}", json={"planned_date": d(5)})
    task = await _task(client, session["id"])
    # Its day is the planned date now; a due date left on the old day would read
    # as past due once that day passes.
    assert (task["planned_date"], task["due_date"]) == (d(5), None)


async def test_a_placed_sessions_new_day_writes_only_the_planned_date(client):
    _, (session,) = await _placed(client, _run(d(3)))
    await client.patch(f"/api/plan-tasks/{session['id']}", json={"day": d(4)})
    task = await _task(client, session["id"])
    assert (task["planned_date"], task["due_date"]) == (d(4), None)


async def test_a_session_taken_off_the_calendar_elsewhere_keeps_its_time(client):
    plan, (session,) = await _placed(client, _run(d(3), time="06:15"))
    await client.patch(f"/api/tasks/{session['id']}", json={"planned_date": None, "planned_time": None})
    seen = (await _detail(client, plan["id"]))["tasks"][0]
    assert (seen["on_calendar"], seen["time"]) == (False, "06:15:00")


async def test_each_draft_sessions_time_is_its_own(client):
    plan = await _plan(client, tasks=[_run(d(3)), _run(d(4), title="Tempo")])
    a, b = (await _detail(client, plan["id"]))["tasks"]
    await client.patch(f"/api/plan-tasks/{a['id']}", json={"time": "06:30"})
    await client.patch(f"/api/plan-tasks/{b['id']}", json={"time": "07:00"})
    times = {t["id"]: t["time"] for t in (await _detail(client, plan["id"]))["tasks"]}
    assert times == {a["id"]: "06:30:00", b["id"]: "07:00:00"}


async def test_a_missed_session_stays_on_its_own_week(client):
    _, (session,) = await _placed(client, _run(d(-8)))
    week = (await client.get(f"/api/weeks/{_monday(d(-8))}")).json()
    assert session["id"] in {t["id"] for t in week["tasks"]}


async def test_sessions_come_back_in_day_order(client):
    plan = await _plan(client, tasks=[_run(d(5), title="later"), _run(d(2), title="sooner")])
    assert [t["title"] for t in (await _detail(client, plan["id"]))["tasks"]] == ["sooner", "later"]
