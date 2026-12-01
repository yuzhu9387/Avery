"""Plans: the plan itself, its criteria and phases, items and check-ins.

Calendar behaviour (schedule, shift, finish) lives in test_plan_calendar.py and
test_plan_lifecycle.py; the pure derivations in test_plan_progress.py.
"""

from datetime import date, timedelta

SIGNUP_B = {"email": "plans-b@example.com", "password": "password-b1", "name": "User B"}


async def _tag(client, name="Fitness", color="#8FA8A2"):
    return (await client.post("/api/tags", json={"name": name, "color": color})).json()["id"]


async def _plan(client, **over) -> dict:
    body = {"title": "马拉松备赛"}
    body.update(over)
    response = await client.post("/api/plans", json=body)
    assert response.status_code == 201, response.text
    return response.json()


# ------------------------------------------------------------------ plan CRUD


async def test_create_plan_defaults(client):
    plan = await _plan(client)
    assert plan["title"] == "马拉松备赛"
    assert plan["status"] == "draft"
    assert plan["outcome"] is None
    assert plan["criteria"] == []
    assert plan["phases"] == []
    assert plan["tag_ids"] == []
    assert plan["final"] is None


async def test_create_plan_with_criteria_and_phases_assigns_ids(client):
    plan = await _plan(
        client,
        criteria=[{"text": "全程不走路完赛"}, {"text": "用时 5 小时以内"}],
        phases=[
            {"name": "W01", "theme": "建立基准", "start_date": "2026-12-01", "end_date": "2026-12-06"},
            {"name": "W02", "theme": "有氧基础", "start_date": "2026-12-07", "end_date": "2026-12-13"},
        ],
    )
    ids = [c["id"] for c in plan["criteria"]] + [p["id"] for p in plan["phases"]]
    assert all(ids)
    assert len(set(ids)) == 4
    assert [c["result"] for c in plan["criteria"]] == [None, None]
    assert plan["phases"][0]["theme"] == "建立基准"


async def test_patch_criteria_keeps_ids_and_assigns_new_ones(client):
    plan = await _plan(client, criteria=[{"text": "keep me"}, {"text": "drop me"}])
    kept, dropped = plan["criteria"]
    patched = await client.patch(
        f"/api/plans/{plan['id']}",
        json={"criteria": [{"id": kept["id"], "text": "kept, reworded"}, {"text": "brand new"}]},
    )
    assert patched.status_code == 200, patched.text
    first, second = patched.json()["criteria"]
    assert first["id"] == kept["id"]
    assert first["text"] == "kept, reworded"
    assert second["id"] not in (kept["id"], dropped["id"])


async def test_overlapping_phases_rejected(client):
    response = await client.post(
        "/api/plans",
        json={
            "title": "p",
            "phases": [
                {"name": "W01", "start_date": "2026-12-01", "end_date": "2026-12-06"},
                {"name": "W02", "start_date": "2026-12-06", "end_date": "2026-12-12"},
            ],
        },
    )
    assert response.status_code == 422


async def test_phase_end_before_start_rejected(client):
    response = await client.post(
        "/api/plans",
        json={
            "title": "p",
            "phases": [{"name": "W01", "start_date": "2026-12-06", "end_date": "2026-12-01"}],
        },
    )
    assert response.status_code == 422


async def test_title_over_200_rejected(client):
    response = await client.post("/api/plans", json={"title": "x" * 201})
    assert response.status_code == 422


async def test_unknown_tag_rejected(client):
    response = await client.post("/api/plans", json={"title": "p", "tag_ids": [9999]})
    assert response.status_code == 422
    assert "unknown tag ids" in response.json()["detail"]


async def test_log_accomplishment(client):
    logged = await client.post(
        "/api/plans",
        json={
            "title": "10K 完赛",
            "status": "done",
            "outcome": "achieved",
            "closed_on": "2026-11-15",
            "retro": "周中的力量训练最容易漏。",
            "criteria": [{"text": "完赛", "result": "met", "actual": "1:08:20"}],
        },
    )
    assert logged.status_code == 201, logged.text
    body = logged.json()
    assert body["status"] == "done"
    assert body["outcome"] == "achieved"
    assert body["closed_on"] == "2026-11-15"
    assert body["criteria"][0]["result"] == "met"


async def test_log_accomplishment_requires_outcome(client):
    response = await client.post("/api/plans", json={"title": "p", "status": "done"})
    assert response.status_code == 422


async def test_log_accomplishment_forbids_items(client):
    response = await client.post(
        "/api/plans",
        json={
            "title": "p",
            "status": "done",
            "outcome": "achieved",
            "items": [{"day": "2026-11-01", "title": "a run"}],
        },
    )
    assert response.status_code == 422


async def test_outcome_without_done_rejected(client):
    response = await client.post("/api/plans", json={"title": "p", "outcome": "achieved"})
    assert response.status_code == 422


async def test_patch_clears_dates_with_explicit_null(client):
    plan = await _plan(client, start_date="2026-12-01", end_date="2027-03-28")
    cleared = await client.patch(f"/api/plans/{plan['id']}", json={"end_date": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["end_date"] is None
    assert cleared.json()["start_date"] == "2026-12-01"


async def test_patch_rejects_null_title(client):
    plan = await _plan(client)
    response = await client.patch(f"/api/plans/{plan['id']}", json={"title": None})
    assert response.status_code == 422


async def test_patch_updates_fields_and_bumps_updated_at(client):
    tag_id = await _tag(client)
    plan = await _plan(client)
    patched = await client.patch(
        f"/api/plans/{plan['id']}",
        json={"goal": "3/28 完成第一个全马", "tag_ids": [tag_id], "default_start_time": "08:15:00"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["goal"] == "3/28 完成第一个全马"
    assert body["tag_ids"] == [tag_id]
    assert body["default_start_time"] == "08:15:00"
    assert body["updated_at"] >= plan["updated_at"]


async def test_done_plan_refuses_structural_patch(client):
    plan = await _plan(client, status="done", outcome="achieved", closed_on="2026-11-15")
    structural = await client.patch(
        f"/api/plans/{plan['id']}",
        json={"phases": [{"name": "W01", "start_date": "2026-11-01", "end_date": "2026-11-07"}]},
    )
    assert structural.status_code == 409
    retro = await client.patch(f"/api/plans/{plan['id']}", json={"retro": "下次早点开始。"})
    assert retro.status_code == 200
    assert retro.json()["retro"] == "下次早点开始。"


async def test_list_plans_newest_first(client):
    first = await _plan(client, title="first")
    second = await _plan(client, title="second")
    listed = (await client.get("/api/plans")).json()
    assert [p["id"] for p in listed] == [second["id"], first["id"]]


async def test_get_unknown_plan_is_404(client):
    assert (await client.get("/api/plans/9999")).status_code == 404


async def test_another_users_plan_is_invisible(make_client, client):
    plan = await _plan(client)
    other = make_client()
    assert (await other.post("/api/auth/signup", json=SIGNUP_B)).status_code == 201
    assert (await other.get(f"/api/plans/{plan['id']}")).status_code == 404
    assert (
        await other.patch(f"/api/plans/{plan['id']}", json={"title": "hijacked"})
    ).status_code == 404
    assert (await other.get("/api/plans")).json() == []
    assert (await client.get(f"/api/plans/{plan['id']}")).json()["title"] == "马拉松备赛"


# unused import guard: timedelta/date are used by the item and check-in tests below
_ = (date, timedelta)
