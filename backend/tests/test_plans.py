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


# ---------------------------------------------------------------------- items


async def _detail(client, plan_id: int) -> dict:
    response = await client.get(f"/api/plans/{plan_id}")
    assert response.status_code == 200, response.text
    return response.json()


async def test_create_plan_with_inline_items(client):
    plan = await _plan(
        client,
        items=[
            {"day": "2026-12-01", "label": "力量", "title": "力量 A", "sort_order": 1},
            {"day": "2026-12-01", "label": "训练跑", "title": "轻松跑 3 km", "sort_order": 0},
            {"day": "2026-11-30", "kind": "rest"},
        ],
    )
    assert plan["item_count"] == 3
    detail = await _detail(client, plan["id"])
    assert [(i["day"], i["title"]) for i in detail["items"]] == [
        ("2026-11-30", ""),
        ("2026-12-01", "轻松跑 3 km"),
        ("2026-12-01", "力量 A"),
    ]
    assert detail["items"][0]["kind"] == "rest"
    assert detail["items"][1]["task_id"] is None
    assert detail["checkins"] == []


async def test_add_items_accepts_one_or_a_list(client):
    plan = await _plan(client)
    one = await client.post(
        f"/api/plans/{plan['id']}/items", json={"day": "2026-12-02", "title": "3K 基准测试"}
    )
    assert one.status_code == 201, one.text
    assert [i["title"] for i in one.json()] == ["3K 基准测试"]
    many = await client.post(
        f"/api/plans/{plan['id']}/items",
        json=[{"day": "2026-12-03", "title": "力量 B"}, {"day": "2026-12-04", "title": "轻松跑"}],
    )
    assert many.status_code == 201, many.text
    assert len(many.json()) == 2
    assert len((await _detail(client, plan["id"]))["items"]) == 3


async def test_session_requires_title_rest_does_not(client):
    plan = await _plan(client)
    untitled = await client.post(f"/api/plans/{plan['id']}/items", json={"day": "2026-12-02"})
    assert untitled.status_code == 422
    rest = await client.post(
        f"/api/plans/{plan['id']}/items", json={"day": "2026-12-05", "kind": "rest"}
    )
    assert rest.status_code == 201


async def test_label_over_32_rejected(client):
    plan = await _plan(client)
    response = await client.post(
        f"/api/plans/{plan['id']}/items",
        json={"day": "2026-12-02", "title": "t", "label": "x" * 33},
    )
    assert response.status_code == 422


async def test_item_outside_plan_dates_and_phases_is_accepted(client):
    plan = await _plan(
        client,
        start_date="2026-12-01",
        end_date="2026-12-31",
        phases=[{"name": "W01", "start_date": "2026-12-01", "end_date": "2026-12-06"}],
    )
    response = await client.post(
        f"/api/plans/{plan['id']}/items", json={"day": "2027-02-14", "title": "加练"}
    )
    assert response.status_code == 201


async def test_patch_item_fields_and_result(client):
    plan = await _plan(client, items=[{"day": "2026-12-02", "title": "3K 基准测试"}])
    item_id = (await _detail(client, plan["id"]))["items"][0]["id"]
    patched = await client.patch(
        f"/api/plan-items/{item_id}",
        json={
            "title": "3K 测试",
            "label": "测试跑",
            "start_time": "08:15:00",
            "duration_minutes": 45,
            "result": "21:40 · 平均心率 152",
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["title"] == "3K 测试"
    assert body["label"] == "测试跑"
    assert body["start_time"] == "08:15:00"
    assert body["duration_minutes"] == 45
    assert body["result"] == "21:40 · 平均心率 152"


async def test_patch_item_clears_time_with_null(client):
    plan = await _plan(
        client, items=[{"day": "2026-12-02", "title": "t", "start_time": "08:15:00"}]
    )
    item_id = (await _detail(client, plan["id"]))["items"][0]["id"]
    cleared = await client.patch(f"/api/plan-items/{item_id}", json={"start_time": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["start_time"] is None
    nulled_title = await client.patch(f"/api/plan-items/{item_id}", json={"title": None})
    assert nulled_title.status_code == 422


async def test_patch_item_cannot_blank_a_sessions_title(client):
    plan = await _plan(client, items=[{"day": "2026-12-02", "title": "t"}])
    item_id = (await _detail(client, plan["id"]))["items"][0]["id"]
    response = await client.patch(f"/api/plan-items/{item_id}", json={"title": "  "})
    assert response.status_code == 422


async def test_delete_item(client):
    plan = await _plan(client, items=[{"day": "2026-12-02", "title": "t"}])
    item_id = (await _detail(client, plan["id"]))["items"][0]["id"]
    deleted = await client.delete(f"/api/plan-items/{item_id}")
    assert deleted.status_code == 204
    assert (await _detail(client, plan["id"]))["items"] == []
    assert (await client.delete(f"/api/plan-items/{item_id}")).status_code == 404


# ------------------------------------------------------------------ check-ins


async def test_checkin_crud(client):
    plan = await _plan(client)
    created = await client.post(
        f"/api/plans/{plan['id']}/checkins",
        json={"note": "这周两次都完成了。", "decision": "continue"},
    )
    assert created.status_code == 201, created.text
    checkin = created.json()
    assert checkin["decision"] == "continue"
    assert checkin["day"] == date.today().isoformat()

    patched = await client.patch(
        f"/api/plan-checkins/{checkin['id']}", json={"note": "改一下。", "decision": "adjust"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["note"] == "改一下。"
    assert patched.json()["decision"] == "adjust"

    listed = (await _detail(client, plan["id"]))["checkins"]
    assert [c["id"] for c in listed] == [checkin["id"]]

    assert (await client.delete(f"/api/plan-checkins/{checkin['id']}")).status_code == 204
    assert (await _detail(client, plan["id"]))["checkins"] == []


async def test_checkins_are_newest_first(client):
    plan = await _plan(client)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    older = await client.post(
        f"/api/plans/{plan['id']}/checkins", json={"decision": "continue", "day": yesterday}
    )
    newer = await client.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "adjust"})
    listed = (await _detail(client, plan["id"]))["checkins"]
    assert [c["id"] for c in listed] == [newer.json()["id"], older.json()["id"]]


async def test_checkin_rejects_unknown_decision(client):
    plan = await _plan(client)
    response = await client.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "pause"})
    assert response.status_code == 422


async def test_done_plan_refuses_item_and_checkin_changes_but_accepts_result(client, session):
    # A logged accomplishment has no items, so put one on the row directly: this
    # is the state a real plan is in after Finish.
    from app.models import PlanItem

    plan = await _plan(client, status="done", outcome="achieved", closed_on="2026-11-15")
    item = PlanItem(plan_id=plan["id"], day=date(2026, 11, 1), title="跑了")
    session.add(item)
    await session.commit()

    added = await client.post(
        f"/api/plans/{plan['id']}/items", json={"day": "2026-11-02", "title": "x"}
    )
    assert added.status_code == 409
    retitled = await client.patch(f"/api/plan-items/{item.id}", json={"title": "y"})
    assert retitled.status_code == 409
    assert (await client.delete(f"/api/plan-items/{item.id}")).status_code == 409
    checked_in = await client.post(
        f"/api/plans/{plan['id']}/checkins", json={"decision": "continue"}
    )
    assert checked_in.status_code == 409
    result = await client.patch(f"/api/plan-items/{item.id}", json={"result": "58:20"})
    assert result.status_code == 200
    assert result.json()["result"] == "58:20"


async def test_another_users_items_and_checkins_are_invisible(make_client, client):
    plan = await _plan(client, items=[{"day": "2026-12-02", "title": "t"}])
    item_id = (await _detail(client, plan["id"]))["items"][0]["id"]
    checkin_id = (
        await client.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "continue"})
    ).json()["id"]

    other = make_client()
    assert (await other.post("/api/auth/signup", json=SIGNUP_B)).status_code == 201
    assert (
        await other.post(f"/api/plans/{plan['id']}/items", json={"day": "2026-12-03", "title": "x"})
    ).status_code == 404
    assert (
        await other.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "drop"})
    ).status_code == 404
    assert (
        await other.patch(f"/api/plan-items/{item_id}", json={"title": "hijacked"})
    ).status_code == 404
    assert (await other.delete(f"/api/plan-items/{item_id}")).status_code == 404
    assert (
        await other.patch(f"/api/plan-checkins/{checkin_id}", json={"note": "hijacked"})
    ).status_code == 404
    assert (await other.delete(f"/api/plan-checkins/{checkin_id}")).status_code == 404

    detail = await _detail(client, plan["id"])
    assert detail["items"][0]["title"] == "t"
    assert len(detail["checkins"]) == 1


# ------------------------------------------------------------ derived values


async def test_detail_reports_state_and_progress_with_injected_today(client):
    plan = await _plan(
        client,
        items=[
            {"day": "2026-12-02", "title": "3K 基准测试"},
            {"day": "2026-12-05", "kind": "rest"},
        ],
    )
    response = await client.get(f"/api/plans/{plan['id']}", params={"today": "2026-12-20"})
    assert response.status_code == 200, response.text
    detail = response.json()
    session_item, rest_item = sorted(detail["items"], key=lambda i: i["kind"] != "session")
    # A draft is not on the calendar, so nothing in it can be missed yet.
    assert session_item["state"] == "planned"
    assert session_item["effective_day"] == "2026-12-02"
    assert session_item["effective_start"] is None
    assert session_item["event_id"] is None
    assert session_item["completed_at"] is None
    assert rest_item["state"] == "rest"
    progress = detail["progress"]
    assert (progress["total"], progress["due"], progress["done"]) == (1, 0, 0)
    assert progress["health"] is None
    assert progress["check_in_due"] is False


async def test_effective_slot_uses_the_plans_default_time(client):
    plan = await _plan(
        client,
        default_start_time="07:30:00",
        default_minutes=45,
        items=[{"day": "2026-12-02", "title": "轻松跑"}],
    )
    item = (await _detail(client, plan["id"]))["items"][0]
    assert item["effective_start"] == "2026-12-02T07:30:00"
    assert item["effective_end"] == "2026-12-02T08:15:00"


async def test_list_carries_progress_and_current_phase(client):
    await _plan(
        client,
        phases=[{"name": "W01", "start_date": "2026-12-01", "end_date": "2026-12-06"}],
        items=[{"day": "2026-12-02", "title": "t"}],
    )
    listed = (await client.get("/api/plans", params={"today": "2026-12-03"})).json()
    progress = listed[0]["progress"]
    assert progress["total"] == 1
    assert progress["current_phase_id"] == listed[0]["phases"][0]["id"]
    assert progress["phases"] == [{"id": listed[0]["phases"][0]["id"], "done": 0, "total": 1}]


async def test_item_responses_carry_state(client):
    plan = await _plan(client)
    added = await client.post(
        f"/api/plans/{plan['id']}/items", json={"day": "2026-12-02", "title": "t"}
    )
    assert added.json()[0]["state"] == "planned"
    patched = await client.patch(
        f"/api/plan-items/{added.json()[0]['id']}", json={"skipped": True}
    )
    assert patched.json()["state"] == "skipped"


async def test_checkin_freezes_a_snapshot(client):
    plan = await _plan(client, items=[{"day": "2026-12-02", "title": "t"}])
    checkin = (
        await client.post(f"/api/plans/{plan['id']}/checkins", json={"decision": "continue"})
    ).json()
    assert set(checkin["snapshot"]) == {
        "done", "due", "missed", "skipped", "total", "adherence", "health",
    }
    assert checkin["snapshot"]["total"] == 1

    await client.post(f"/api/plans/{plan['id']}/items", json={"day": "2026-12-03", "title": "u"})
    again = (await _detail(client, plan["id"]))["checkins"][0]
    assert again["snapshot"] == checkin["snapshot"]
