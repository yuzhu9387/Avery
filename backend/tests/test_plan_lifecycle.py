"""Finishing, reopening and deleting a plan, and what each does to the calendar."""

from datetime import date, timedelta

TODAY = date.today()


def d(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def _session(day: str, title: str) -> dict:
    return {"day": day, "title": title, "start_time": "08:15:00", "duration_minutes": 60}


async def _plan(client, **over) -> dict:
    body = {"title": "马拉松备赛"}
    body.update(over)
    response = await client.post("/api/plans", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def _detail(client, plan_id: int, **params) -> dict:
    response = await client.get(f"/api/plans/{plan_id}", params=params or None)
    assert response.status_code == 200, response.text
    return response.json()


async def _running_plan(client) -> tuple[dict, dict[str, dict]]:
    """A plan with one done session, one missed and one still to come."""
    plan = await _plan(
        client,
        criteria=[{"text": "全程不走路完赛"}, {"text": "用时 5 小时以内"}],
        items=[
            _session(d(-3), "done one"),
            _session(d(-2), "missed one"),
            _session(d(5), "future one"),
        ],
    )
    ids = [i["id"] for i in (await _detail(client, plan["id"]))["items"]]
    # Named, because a whole-plan schedule leaves past sessions off the calendar.
    detail = (await client.post(f"/api/plans/{plan['id']}/schedule", json={"item_ids": ids})).json()
    items = {i["title"]: i for i in detail["items"]}
    await client.post(f"/api/events/{items['done one']['event_id']}/complete")
    return detail, items


def _grades(plan: dict, result="met") -> list[dict]:
    return [{"id": c["id"], "result": result, "actual": "x"} for c in plan["criteria"]]


async def _finish(client, plan: dict, **body):
    payload = {"outcome": "partial", "criteria": _grades(plan), "retro": "力量训练最容易漏。"}
    payload.update(body)
    return await client.post(f"/api/plans/{plan['id']}/finish", json=payload)


# -------------------------------------------------------------------- finish


async def test_finish_grades_criteria_and_freezes_numbers(client):
    plan, _ = await _running_plan(client)
    grades = [
        {"id": plan["criteria"][0]["id"], "result": "met", "actual": "没走路"},
        {"id": plan["criteria"][1]["id"], "result": "missed", "actual": "5:12"},
    ]
    response = await _finish(client, plan, criteria=grades)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "done"
    assert body["outcome"] == "partial"
    assert body["closed_on"] == d(0)
    assert body["retro"] == "力量训练最容易漏。"
    assert [(c["result"], c["actual"]) for c in body["criteria"]] == [
        ("met", "没走路"), ("missed", "5:12"),
    ]
    assert body["final"] == {
        "done": 1, "due": 2, "missed": 1, "skipped": 0, "total": 3,
        "adherence": 0.5, "health": "at_risk",
    }
    listed = next(p for p in (await client.get("/api/plans")).json() if p["id"] == plan["id"])
    progress = listed["progress"]
    assert (progress["done"], progress["due"], progress["missed"], progress["adherence"]) == (
        1, 2, 1, 0.5,
    )
    assert progress["health"] is None


async def test_finish_lets_go_of_every_not_done_item(client):
    plan, items = await _running_plan(client)
    await _finish(client, plan)

    for title in ("missed one", "future one"):
        task = (await client.get(f"/api/tasks/{items[title]['task_id']}")).json()
        assert task["status"] == "archived"
        assert (await client.get(f"/api/events/{items[title]['event_id']}")).status_code == 404

    done_task = (await client.get(f"/api/tasks/{items['done one']['task_id']}")).json()
    assert done_task["status"] == "done"
    done_card = (await client.get(f"/api/events/{items['done one']['event_id']}")).json()
    assert done_card["completed_at"] is not None

    active = (await client.get("/api/tasks")).json()
    assert {t["id"] for t in active} == {items["done one"]["task_id"]}

    after = {i["title"]: i for i in (await _detail(client, plan["id"]))["items"]}
    assert after["done one"]["state"] == "done"
    assert after["missed one"]["state"] == "missed"
    assert after["future one"]["task_id"] is None


async def test_finished_numbers_do_not_move(client):
    plan, _ = await _running_plan(client)
    await _finish(client, plan)
    now = (await _detail(client, plan["id"]))["progress"]
    later = (await _detail(client, plan["id"], today=d(40)))["progress"]
    assert later == now


async def test_finish_requires_every_grade_unless_dropped(client):
    plan, _ = await _running_plan(client)
    one_grade = _grades(plan)[:1]
    assert (await _finish(client, plan, criteria=one_grade)).status_code == 422
    assert (await _finish(client, plan, outcome="dropped", criteria=[])).status_code == 200


async def test_finish_rejects_unknown_criterion_and_finishing_twice(client):
    plan, _ = await _running_plan(client)
    bad = _grades(plan) + [{"id": "nope", "result": "met"}]
    assert (await _finish(client, plan, criteria=bad)).status_code == 422
    assert (await _finish(client, plan)).status_code == 200
    assert (await _finish(client, plan)).status_code == 409


async def test_finish_with_no_items_and_no_criteria(client):
    plan = await _plan(client)
    response = await _finish(client, plan, outcome="achieved", criteria=[])
    assert response.status_code == 200, response.text
    assert response.json()["final"]["total"] == 0


async def test_finish_on_a_chosen_day(client):
    plan, _ = await _running_plan(client)
    body = (await _finish(client, plan, closed_on=d(-1))).json()
    assert body["closed_on"] == d(-1)


# -------------------------------------------------------------------- reopen


async def test_reopen(client):
    plan, items = await _running_plan(client)
    await _finish(client, plan)
    response = await client.post(f"/api/plans/{plan['id']}/reopen")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "active"
    assert (body["outcome"], body["closed_on"], body["final"]) == (None, None, None)
    assert [c["result"] for c in body["criteria"]] == ["met", "met"]
    assert body["retro"] == "力量训练最容易漏。"

    again = (await client.post(f"/api/plans/{plan['id']}/schedule", json={})).json()
    future = next(i for i in again["items"] if i["title"] == "future one")
    assert future["state"] == "scheduled"


async def test_logged_accomplishment_reopens_as_draft(client):
    plan = await _plan(client, status="done", outcome="achieved")
    body = (await client.post(f"/api/plans/{plan['id']}/reopen")).json()
    assert body["status"] == "draft"


async def test_reopen_an_open_plan_is_409(client):
    plan = await _plan(client)
    assert (await client.post(f"/api/plans/{plan['id']}/reopen")).status_code == 409


# -------------------------------------------------------------------- delete


async def test_delete_plan_counts_and_leaves_history(client):
    plan, items = await _running_plan(client)
    response = await client.delete(f"/api/plans/{plan['id']}")
    assert response.status_code == 200, response.text
    assert response.json() == {"cards_removed": 2, "tasks_archived": 2}
    assert (await client.get(f"/api/plans/{plan['id']}")).status_code == 404
    assert (await client.get(f"/api/tasks/{items['done one']['task_id']}")).json()["status"] == "done"
    assert (await client.get(f"/api/events/{items['done one']['event_id']}")).status_code == 200


async def test_delete_and_finish_after_tasks_changed_elsewhere(client):
    plan, items = await _running_plan(client)
    await client.delete(f"/api/tasks/{items['future one']['task_id']}")
    finished = await _finish(client, plan)
    assert finished.status_code == 200, finished.text

    other, other_items = await _running_plan(client)
    await client.delete(f"/api/tasks/{other_items['future one']['task_id']}")
    response = await client.delete(f"/api/plans/{other['id']}")
    assert response.status_code == 200, response.text
    # The missed one's card and task, plus the released task's leftover card.
    assert response.json() == {"cards_removed": 2, "tasks_archived": 1}


async def test_delete_draft_plan(client):
    plan = await _plan(client, items=[_session(d(5), "t")])
    response = await client.delete(f"/api/plans/{plan['id']}")
    assert response.json() == {"cards_removed": 0, "tasks_archived": 0}


async def test_lifecycle_on_another_users_plan_is_404(make_client, client):
    plan, _ = await _running_plan(client)
    other = make_client()
    signup = {"email": "plans-life-b@example.com", "password": "password-b1", "name": "B"}
    assert (await other.post("/api/auth/signup", json=signup)).status_code == 201
    assert (await _finish(other, plan)).status_code == 404
    assert (await other.post(f"/api/plans/{plan['id']}/reopen")).status_code == 404
    assert (await other.post(f"/api/plans/{plan['id']}/shift", json={"days": 7})).status_code == 404
    assert (await other.delete(f"/api/plans/{plan['id']}")).status_code == 404
    assert (await _detail(client, plan["id"]))["status"] == "active"


# ------------------------------------------------------------ review fixes


async def test_finish_refuses_a_closing_day_in_the_future(client):
    plan, _ = await _running_plan(client)
    response = await _finish(client, plan, closed_on=d(30))
    assert response.status_code == 422
    assert (await _detail(client, plan["id"]))["status"] == "active"


async def test_logging_an_accomplishment_in_the_future_is_refused(client):
    response = await client.post(
        "/api/plans",
        json={"title": "t", "status": "done", "outcome": "achieved", "closed_on": d(5)},
    )
    assert response.status_code == 422


async def test_finish_closes_the_plan_only_after_letting_go(client, monkeypatch):
    import pytest

    from app.services import plan_calendar

    plan, items = await _running_plan(client)
    real_let_go = plan_calendar.let_go
    calls = {"n": 0}

    async def failing_let_go(session, item, user_id):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("provider hiccup")
        return await real_let_go(session, item, user_id)

    monkeypatch.setattr(plan_calendar, "let_go", failing_let_go)
    with pytest.raises(RuntimeError):
        await _finish(client, plan)
    # Still open, so finishing again can complete the job.
    assert (await _detail(client, plan["id"]))["status"] == "active"

    monkeypatch.setattr(plan_calendar, "let_go", real_let_go)
    again = await _finish(client, plan)
    assert again.status_code == 200, again.text
    assert again.json()["final"]["done"] == 1
    for title in ("missed one", "future one"):
        task = (await client.get(f"/api/tasks/{items[title]['task_id']}")).json()
        assert task["status"] == "archived"
