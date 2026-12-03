"""Plans over HTTP: the plan row, its goals, criteria and phases, its tasks,
check-ins, accomplishments, and who may see what."""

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


# ------------------------------------------------------------------- create


async def test_create_a_whole_plan_in_one_call(client):
    tag_id = await _tag(client)
    plan = await _plan(
        client,
        description="First half marathon, under two hours.",
        start_date=d(0),
        end_date=d(60),
        tag_ids=[tag_id],
        goals=[{"text": "Sub-2:00 half", "level": 1}, {"text": "Run 3× a week", "level": 2}],
        criteria=[{"text": "Finish under 2:00:00"}],
        phases=[{"name": "Base", "start_date": d(0), "end_date": d(13)}],
        tasks=[
            {"title": "Easy run 8 km", "notes": "Conversational pace", "day": d(2), "time": "06:30", "minutes": 56},
            {"title": "Long run 14 km", "day": d(5)},
        ],
    )
    assert plan["status"] == "draft"
    assert plan["description"] == "First half marathon, under two hours."
    assert [g["level"] for g in plan["goals"]] == [1, 2]
    assert all(g["id"] for g in plan["goals"])
    assert plan["task_count"] == 2
    for gone in ("goal", "why", "day_notes", "default_start_time", "default_minutes"):
        assert gone not in plan

    detail = await _detail(client, plan["id"])
    first = detail["tasks"][0]
    assert first["title"] == "Easy run 8 km"
    assert first["notes"] == "Conversational pace"
    assert first["day"] == d(2)
    assert first["time"] == "06:30:00"
    assert first["minutes"] == 56
    assert first["state"] == "planned"
    assert (first["start"], first["end"]) == (f"{d(2)}T06:30:00", f"{d(2)}T07:26:00")


async def test_day_notes_are_gone(client):
    plan = await _plan(client, day_notes=[{"day": d(1), "text": "Rest day"}])
    assert "day_notes" not in plan


async def test_plan_tasks_are_real_tasks_with_the_plan_category(client):
    tag_id = await _tag(client)
    plan = await _plan(client, tag_ids=[tag_id], tasks=[{"title": "Easy run", "day": d(2), "minutes": 40}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]

    task = (await client.get(f"/api/tasks/{task_id}")).json()
    assert task["name"] == "Easy run"
    assert task["tag_ids"] == [tag_id]
    # Its day is both When and Due, so it is on the calendar straight away.
    assert (task["planned_date"], task["due_date"]) == (d(2), d(2))
    assert task["est_minutes"] == 40
    assert task["plan_id"] == plan["id"]
    assert task["status"] == "todo"


async def test_a_task_needs_a_title(client):
    response = await client.post("/api/plans", json={"title": "p", "tasks": [{"title": "  ", "day": d(1)}]})
    assert response.status_code == 422
    assert "a task needs a title" in response.text


async def test_a_goal_level_is_one_to_three(client):
    response = await client.post("/api/plans", json={"title": "p", "goals": [{"text": "x", "level": 4}]})
    assert response.status_code == 422


async def test_unknown_category_is_refused(client):
    response = await client.post("/api/plans", json={"title": "p", "tag_ids": [999]})
    assert response.status_code == 422


async def test_overlapping_phases_are_refused(client):
    response = await client.post(
        "/api/plans",
        json={
            "title": "p",
            "phases": [
                {"name": "A", "start_date": d(0), "end_date": d(6)},
                {"name": "B", "start_date": d(6), "end_date": d(10)},
            ],
        },
    )
    assert response.status_code == 422


# ------------------------------------------------------------------- update


async def test_goal_ids_survive_a_reorder_and_a_reword(client):
    plan = await _plan(client, goals=[{"text": "A", "level": 1}, {"text": "B", "level": 2}])
    a, b = plan["goals"]
    response = await client.patch(
        f"/api/plans/{plan['id']}",
        json={"goals": [{**b, "level": 3}, {**a, "text": "A, reworded"}, {"text": "C"}]},
    )
    assert response.status_code == 200, response.text
    goals = response.json()["goals"]
    assert [g["id"] for g in goals[:2]] == [b["id"], a["id"]]
    assert goals[0]["level"] == 3
    assert goals[1]["text"] == "A, reworded"
    assert goals[2]["id"] not in (a["id"], b["id"])
    assert goals[2]["level"] == 1


async def test_a_made_up_goal_id_gets_a_fresh_one(client):
    plan = await _plan(client)
    goals = (
        await client.patch(f"/api/plans/{plan['id']}", json={"goals": [{"id": "deadbeef", "text": "x"}]})
    ).json()["goals"]
    assert goals[0]["id"] != "deadbeef"


async def test_update_description_and_title(client):
    plan = await _plan(client)
    response = await client.patch(
        f"/api/plans/{plan['id']}", json={"title": "Half marathon 2027", "description": "Under 2h."}
    )
    assert response.json()["title"] == "Half marathon 2027"
    assert response.json()["description"] == "Under 2h."


async def test_null_title_is_refused(client):
    plan = await _plan(client)
    assert (await client.patch(f"/api/plans/{plan['id']}", json={"title": None})).status_code == 422
    assert (await client.patch(f"/api/plans/{plan['id']}", json={"goals": None})).status_code == 422


# ---------------------------------------------------------------- plan tasks


async def test_add_one_or_many_tasks(client):
    plan = await _plan(client)
    one = await client.post(f"/api/plans/{plan['id']}/tasks", json={"title": "Easy run", "day": d(1)})
    assert one.status_code == 201, one.text
    assert one.json()[0]["title"] == "Easy run"

    many = await client.post(
        f"/api/plans/{plan['id']}/tasks",
        json=[{"title": "Tempo", "day": d(3), "time": "07:00"}, {"title": "Long", "day": d(6)}],
    )
    assert [t["title"] for t in many.json()] == ["Tempo", "Long"]
    assert (await _detail(client, plan["id"]))["task_count"] == 3


async def test_edit_title_and_notes(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(1)}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    response = await client.patch(
        f"/api/plan-tasks/{task_id}", json={"title": "Easy run 8 km", "notes": "6:20/km"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["title"], body["notes"]) == ("Easy run 8 km", "6:20/km")
    task = (await client.get(f"/api/tasks/{task_id}")).json()
    assert (task["name"], task["notes"]) == ("Easy run 8 km", "6:20/km")


async def test_edit_refuses_a_blank_or_null_title(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(1)}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    assert (await client.patch(f"/api/plan-tasks/{task_id}", json={"title": "  "})).status_code == 422
    assert (await client.patch(f"/api/plan-tasks/{task_id}", json={"title": None})).status_code == 422
    assert (await client.patch(f"/api/plan-tasks/{task_id}", json={"notes": None})).status_code == 422


async def test_time_and_minutes_can_be_cleared(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(1), "time": "06:30", "minutes": 40}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    body = (await client.patch(f"/api/plan-tasks/{task_id}", json={"time": None, "minutes": None})).json()
    assert body["time"] is None
    assert body["minutes"] is None


async def test_a_task_in_no_plan_is_not_a_plan_task(client):
    task_id = (await client.post("/api/tasks", json={"name": "Groceries"})).json()["id"]
    assert (await client.patch(f"/api/plan-tasks/{task_id}", json={"title": "x"})).status_code == 404
    assert (await client.delete(f"/api/plan-tasks/{task_id}")).status_code == 404


async def test_archiving_on_the_tasks_page_skips_the_task(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(1)}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    assert (await client.delete(f"/api/tasks/{task_id}")).status_code in (200, 204)
    detail = await _detail(client, plan["id"])
    assert detail["tasks"][0]["state"] == "skipped"
    assert detail["progress"]["skipped"] == 1
    assert detail["progress"]["total"] == 0


async def test_completing_on_the_tasks_page_marks_it_done(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(-1)}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    await client.patch(f"/api/tasks/{task_id}", json={"status": "done"})
    detail = await _detail(client, plan["id"])
    assert detail["tasks"][0]["state"] == "done"
    assert detail["tasks"][0]["completed_at"] is not None
    assert detail["progress"]["done"] == 1


async def test_a_task_taken_off_the_calendar_reads_as_undated(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(-3)}])
    await client.post(f"/api/plans/{plan['id']}/start")
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]
    # Its due date follows its planned date off the calendar.
    await client.patch(f"/api/tasks/{task_id}", json={"planned_date": None})
    assert (await client.get(f"/api/tasks/{task_id}")).json()["due_date"] is None
    task = (await _detail(client, plan["id"]))["tasks"][0]
    assert task["day"] is None
    assert task["state"] == "planned"


# ----------------------------------------------------------- accomplishments


async def test_log_an_accomplishment(client):
    plan = await _plan(
        client, status="done", outcome="achieved", closed_on=d(-30), description="Ran it.",
        goals=[{"text": "Finish", "level": 1}],
    )
    assert plan["status"] == "done"
    assert plan["closed_on"] == d(-30)


async def test_an_accomplishment_cannot_carry_tasks(client):
    response = await client.post(
        "/api/plans",
        json={"title": "p", "status": "done", "outcome": "achieved", "tasks": [{"title": "x", "day": d(1)}]},
    )
    assert response.status_code == 422


async def test_an_accomplishment_cannot_close_in_the_future(client):
    response = await client.post(
        "/api/plans", json={"title": "p", "status": "done", "outcome": "achieved", "closed_on": d(3)}
    )
    assert response.status_code == 422


async def test_a_finished_plan_keeps_its_structure_but_not_its_words(client):
    tag_id = await _tag(client)
    plan = await _plan(client, status="done", outcome="achieved", goals=[{"text": "Finish"}])
    pid = plan["id"]
    assert (await client.patch(f"/api/plans/{pid}", json={"phases": []})).status_code == 409
    assert (await client.patch(f"/api/plans/{pid}", json={"tag_ids": [tag_id]})).status_code == 409
    assert (await client.patch(f"/api/plans/{pid}", json={"start_date": d(-9)})).status_code == 409
    words = await client.patch(
        f"/api/plans/{pid}", json={"goals": [{"text": "Finished", "level": 2}], "description": "d", "retro": "r"}
    )
    assert words.status_code == 200, words.text
    assert (await client.post(f"/api/plans/{pid}/tasks", json={"title": "x", "day": d(1)})).status_code == 409


# ------------------------------------------------------------------- list


async def test_list_has_progress_and_newest_first(client):
    first = await _plan(client, title="First")
    second = await _plan(client, title="Second", tasks=[{"title": "x", "day": d(1)}])
    plans = (await client.get("/api/plans")).json()
    assert [p["id"] for p in plans] == [second["id"], first["id"]]
    assert plans[0]["progress"]["total"] == 1
    assert "tasks" not in plans[0]


# --------------------------------------------------------------- check-ins


async def test_a_weekly_review_freezes_the_numbers(client):
    plan = await _plan(client, tasks=[{"title": "x", "day": d(1)}])
    response = await client.post(
        f"/api/plans/{plan['id']}/checkins", json={"note": "Good week.", "decision": "continue"}
    )
    assert response.status_code == 201, response.text
    checkin = response.json()
    # A check-in without a kind is a weekly review.
    assert (checkin["kind"], checkin["decision"]) == ("review", "continue")
    assert checkin["snapshot"]["total"] == 1

    edited = await client.patch(f"/api/plan-checkins/{checkin['id']}", json={"note": "Better than I thought."})
    assert edited.json()["note"] == "Better than I thought."
    assert (await _detail(client, plan["id"]))["checkins"][0]["note"] == "Better than I thought."

    assert (await client.delete(f"/api/plan-checkins/{checkin['id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["checkins"] == []


async def test_a_log_entry_is_a_dated_note_without_a_decision(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(-1)}])
    response = await client.post(
        f"/api/plans/{plan['id']}/checkins",
        json={"kind": "log", "note": "Easy run 8 km, 52:10, avg HR 148", "day": d(-1)},
    )
    assert response.status_code == 201, response.text
    entry = response.json()
    assert (entry["kind"], entry["day"], entry["decision"], entry["snapshot"]) == ("log", d(-1), None, {})

    moved = await client.patch(f"/api/plan-checkins/{entry['id']}", json={"day": d(-2), "note": "8.2 km"})
    assert (moved.json()["day"], moved.json()["note"]) == (d(-2), "8.2 km")
    refused = await client.patch(f"/api/plan-checkins/{entry['id']}", json={"decision": "continue"})
    assert refused.status_code == 422
    assert (await client.patch(f"/api/plan-checkins/{entry['id']}", json={"note": " "})).status_code == 422


async def test_log_and_review_each_take_their_own_fields(client):
    plan = await _plan(client)
    url = f"/api/plans/{plan['id']}/checkins"
    assert (await client.post(url, json={"kind": "log", "note": "Ran", "decision": "continue"})).status_code == 422
    assert (await client.post(url, json={"kind": "log", "note": "  "})).status_code == 422
    assert (await client.post(url, json={"kind": "review", "note": "Week 1"})).status_code == 422
    assert (await client.post(url, json={"kind": "note", "note": "x"})).status_code == 422


async def test_entries_come_newest_first_with_their_kind(client):
    plan = await _plan(client)
    url = f"/api/plans/{plan['id']}/checkins"
    await client.post(url, json={"kind": "log", "note": "Easy run", "day": d(-3)})
    await client.post(url, json={"kind": "review", "decision": "adjust", "day": d(-1)})
    await client.post(url, json={"kind": "log", "note": "Tempo"})
    entries = (await _detail(client, plan["id"]))["checkins"]
    assert [(e["day"], e["kind"]) for e in entries] == [(d(0), "log"), (d(-1), "review"), (d(-3), "log")]


async def test_only_a_weekly_review_answers_a_due_check_in(client):
    plan = await _plan(client, start_date=d(-10), tasks=[{"title": "Easy run", "day": d(-9)}])
    await client.post(f"/api/plans/{plan['id']}/start")
    url = f"/api/plans/{plan['id']}/checkins"
    assert (await _detail(client, plan["id"]))["progress"]["check_in_due"] is True
    await client.post(url, json={"kind": "log", "note": "Easy run"})
    assert (await _detail(client, plan["id"]))["progress"]["check_in_due"] is True
    await client.post(url, json={"kind": "review", "decision": "continue"})
    assert (await _detail(client, plan["id"]))["progress"]["check_in_due"] is False


async def test_shift_is_no_longer_a_decision(client):
    plan = await _plan(client)
    response = await client.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "shift"})
    assert response.status_code == 422


async def test_shift_route_is_gone(client):
    plan = await _plan(client)
    response = await client.post(f"/api/plans/{plan['id']}/shift", json={"days": 7})
    assert response.status_code in (404, 405)


# --------------------------------------------------------------- isolation


async def test_another_users_plan_task_is_a_404(make_client):
    from tests.test_cross_user_isolation import SIGNUP_A, SIGNUP_B, _signup  # noqa: PLC0415

    alice = make_client()
    bob = make_client()
    await _signup(alice, SIGNUP_A)
    await _signup(bob, SIGNUP_B)

    plan = await _plan(alice, tasks=[{"title": "Alice's run", "day": d(1)}])
    task_id = (await _detail(alice, plan["id"]))["tasks"][0]["id"]
    checkin = (await alice.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "continue"})).json()

    assert (await bob.patch(f"/api/plan-tasks/{task_id}", json={"title": "hijacked"})).status_code == 404
    assert (await bob.delete(f"/api/plan-tasks/{task_id}")).status_code == 404
    assert (await bob.post(f"/api/plans/{plan['id']}/tasks", json={"title": "x", "day": d(1)})).status_code == 404
    assert (await bob.post(f"/api/plans/{plan['id']}/start")).status_code == 404
    assert (await bob.patch(f"/api/plan-checkins/{checkin['id']}", json={"note": "x"})).status_code == 404
    assert (await alice.get(f"/api/tasks/{task_id}")).json()["name"] == "Alice's run"


# ------------------------------------------- the task API keeps Due in step


async def test_moving_a_plan_task_moves_its_due_date(client):
    plan = await _plan(client, tasks=[{"title": "Easy run", "day": d(3)}])
    task_id = (await _detail(client, plan["id"]))["tasks"][0]["id"]

    # Dragged on the calendar: a new planned date, no due date in the request.
    moved = (await client.patch(f"/api/tasks/{task_id}", json={"planned_date": d(5)})).json()
    assert (moved["planned_date"], moved["due_date"]) == (d(5), d(5))

    # A due date sent with the move wins.
    both = (
        await client.patch(f"/api/tasks/{task_id}", json={"planned_date": d(6), "due_date": d(9)})
    ).json()
    assert (both["planned_date"], both["due_date"]) == (d(6), d(9))

    # Re-planned onto another day, it follows too.
    replanned = await client.post("/api/tasks/re-plan", json={"task_ids": [task_id], "to_date": d(7)})
    assert replanned.status_code == 200, replanned.text
    assert (replanned.json()[0]["planned_date"], replanned.json()[0]["due_date"]) == (d(7), d(7))


async def test_moving_an_ordinary_task_keeps_its_due_date(client):
    task = (
        await client.post("/api/tasks", json={"name": "Taxes", "due_date": d(10), "planned_date": d(3)})
    ).json()
    moved = (await client.patch(f"/api/tasks/{task['id']}", json={"planned_date": d(5)})).json()
    assert (moved["planned_date"], moved["due_date"]) == (d(5), d(10))
    replanned = (
        await client.post("/api/tasks/re-plan", json={"task_ids": [task["id"]], "to_date": d(6)})
    ).json()
    assert replanned[0]["due_date"] == d(10)
