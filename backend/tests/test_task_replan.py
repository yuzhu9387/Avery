async def _task(client, **body):
    resp = await client.post("/api/tasks", json={"name": "Form", **body})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_re_plan_moves_open_tasks_keeping_time(client):
    timed = await _task(client, planned_date="2026-11-28", planned_time="14:00:00")
    untimed = await _task(client, name="Call", planned_date="2026-11-29")
    loose = await _task(client, name="Loose")
    resp = await client.post(
        "/api/tasks/re-plan",
        json={"task_ids": [timed["id"], untimed["id"], loose["id"]], "to_date": "2026-12-02"},
    )
    assert resp.status_code == 200, resp.text
    by_id = {t["id"]: t for t in resp.json()}
    assert by_id[timed["id"]]["planned_date"] == "2026-12-02"
    assert by_id[timed["id"]]["planned_time"] == "14:00:00"
    assert by_id[untimed["id"]]["planned_time"] is None
    assert by_id[loose["id"]]["planned_date"] == "2026-12-02"


async def test_re_plan_is_all_or_nothing(client):
    task = await _task(client, planned_date="2026-11-28")
    resp = await client.post(
        "/api/tasks/re-plan", json={"task_ids": [task["id"], 99999], "to_date": "2026-12-02"}
    )
    assert resp.status_code == 422
    assert "99999" in resp.json()["detail"]
    assert (await client.get(f"/api/tasks/{task['id']}")).json()["planned_date"] == "2026-11-28"


async def test_re_plan_rejects_done(client):
    done = await _task(client, planned_date="2026-11-28", status="done")
    resp = await client.post("/api/tasks/re-plan", json={"task_ids": [done["id"]], "to_date": "2026-12-02"})
    assert resp.status_code == 422
    assert "already finished" in resp.json()["detail"]


async def test_re_plan_requires_an_id(client):
    resp = await client.post("/api/tasks/re-plan", json={"task_ids": [], "to_date": "2026-12-02"})
    assert resp.status_code == 422


async def test_is_floating_is_gone_from_task_out(client):
    task = await _task(client)
    assert "is_floating" not in task
