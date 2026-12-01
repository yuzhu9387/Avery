"""avery_plans and avery_plan_items against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.plans import avery_plan_items, avery_plans
from tests.mcp_helpers import _install


def _ok(body=None, status=200):
    return lambda r: httpx.Response(status, json=body if body is not None else {})


# --------------------------------------------------------------- avery_plans


async def test_create_sends_nested_criteria_phases_and_items():
    calls = _install(_ok({"id": 1}, 201))
    await avery_plans(
        action="create",
        title="马拉松备赛",
        goal="3/28 完成第一个全马",
        start_date="2026-12-01",
        end_date="2027-03-28",
        tag_ids=[7],
        default_start_time="08:15",
        criteria=["全程不走路完赛", {"text": "用时 5 小时以内"}],
        phases=[{"name": "W01", "theme": "建立基准", "start_date": "2026-12-01", "end_date": "2026-12-06"}],
        items=[
            {"day": "2026-12-01", "label": "训练跑", "title": "轻松跑 3 km", "detail": "可聊天强度"},
            {"day": "2026-12-05", "kind": "rest"},
        ],
    )
    assert calls[0][:2] == ("POST", "/api/plans")
    assert calls[0][3] == {
        "title": "马拉松备赛",
        "goal": "3/28 完成第一个全马",
        "start_date": "2026-12-01",
        "end_date": "2027-03-28",
        "tag_ids": [7],
        "default_start_time": "08:15",
        "criteria": [{"text": "全程不走路完赛"}, {"text": "用时 5 小时以内"}],
        "phases": [{"name": "W01", "theme": "建立基准", "start_date": "2026-12-01", "end_date": "2026-12-06"}],
        "items": [
            {"day": "2026-12-01", "label": "训练跑", "title": "轻松跑 3 km", "detail": "可聊天强度"},
            {"day": "2026-12-05", "kind": "rest"},
        ],
    }


async def test_create_requires_a_title():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="title"):
        await avery_plans(action="create")
    assert calls == []


async def test_list_get_update_delete_hit_the_plan_routes():
    calls = _install(_ok([]))
    await avery_plans(action="list")
    assert calls[-1][:2] == ("GET", "/api/plans")

    calls = _install(_ok({"id": 3}))
    await avery_plans(action="get", plan_id=3)
    assert calls[-1][:2] == ("GET", "/api/plans/3")

    calls = _install(_ok({"id": 3}))
    await avery_plans(action="update", plan_id=3, retro="下次早点开始。")
    assert calls[-1][:2] == ("PATCH", "/api/plans/3")
    assert calls[-1][3] == {"retro": "下次早点开始。"}

    calls = _install(_ok({"cards_removed": 2, "tasks_archived": 2}))
    result = await avery_plans(action="delete", plan_id=3)
    assert calls[-1][:2] == ("DELETE", "/api/plans/3")
    assert result == {"cards_removed": 2, "tasks_archived": 2}


async def test_single_plan_actions_require_plan_id():
    calls = _install(_ok())
    for action in ("get", "update", "delete", "schedule", "shift", "check_in", "finish", "reopen"):
        with pytest.raises(ValueError, match="plan_id"):
            await avery_plans(action=action)
    assert calls == []


async def test_clear_sends_explicit_nulls():
    calls = _install(_ok({"id": 3}))
    await avery_plans(action="update", plan_id=3, clear=["end_date", "default_start_time"])
    assert calls[0][3] == {"end_date": None, "default_start_time": None}


async def test_clear_rejects_unknown_field_before_any_request():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="title"):
        await avery_plans(action="update", plan_id=3, clear=["title"])
    with pytest.raises(ValueError, match="end_date"):
        await avery_plans(action="update", plan_id=3, end_date="2027-04-01", clear=["end_date"])
    assert calls == []


async def test_schedule_shift_finish_reopen_post_to_their_routes():
    calls = _install(_ok({"id": 3}))
    await avery_plans(action="schedule", plan_id=3, phase_id="a1b2c3d4", default_start_time="07:00", default_minutes=45)
    assert calls[-1][:2] == ("POST", "/api/plans/3/schedule")
    assert calls[-1][3] == {"phase_id": "a1b2c3d4", "default_start_time": "07:00", "default_minutes": 45}

    await avery_plans(action="schedule", plan_id=3, item_ids=[5, 6])
    assert calls[-1][3] == {"item_ids": [5, 6]}

    await avery_plans(action="schedule", plan_id=3)
    assert calls[-1][3] == {}

    await avery_plans(action="shift", plan_id=3, days=7, from_day="2026-12-14")
    assert calls[-1][:2] == ("POST", "/api/plans/3/shift")
    assert calls[-1][3] == {"days": 7, "from_day": "2026-12-14"}

    grades = [{"id": "a1b2c3d4", "result": "met", "actual": "4:48"}]
    await avery_plans(action="finish", plan_id=3, outcome="achieved", criteria=grades, retro="r", closed_on="2027-03-28")
    assert calls[-1][:2] == ("POST", "/api/plans/3/finish")
    assert calls[-1][3] == {"outcome": "achieved", "criteria": grades, "retro": "r", "closed_on": "2027-03-28"}

    await avery_plans(action="reopen", plan_id=3)
    assert calls[-1][:2] == ("POST", "/api/plans/3/reopen")


async def test_shift_and_finish_require_their_fields():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="days"):
        await avery_plans(action="shift", plan_id=3)
    with pytest.raises(ValueError, match="outcome"):
        await avery_plans(action="finish", plan_id=3)
    assert calls == []


async def test_check_in_actions():
    calls = _install(_ok({"id": 5}, 201))
    await avery_plans(action="check_in", plan_id=1, note="这周都完成了。", decision="continue")
    assert calls[-1][:2] == ("POST", "/api/plans/1/checkins")
    assert calls[-1][3] == {"note": "这周都完成了。", "decision": "continue"}

    calls = _install(_ok({"id": 5}))
    await avery_plans(action="update_check_in", checkin_id=5, note="改一下。")
    assert calls[-1][:2] == ("PATCH", "/api/plan-checkins/5")
    assert calls[-1][3] == {"note": "改一下。"}

    calls = _install(lambda r: httpx.Response(204))
    result = await avery_plans(action="delete_check_in", checkin_id=5)
    assert calls[-1][:2] == ("DELETE", "/api/plan-checkins/5")
    assert result == {"deleted": 5}


async def test_check_in_requires_a_decision():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="decision"):
        await avery_plans(action="check_in", plan_id=1)
    with pytest.raises(ValueError, match="checkin_id"):
        await avery_plans(action="update_check_in", note="x")
    assert calls == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"action": "create", "title": "t", "start_date": "../agent-tokens"},
        {"action": "create", "title": "t", "end_date": "2026-13-01"},
        {"action": "create", "title": "t", "default_start_time": "8:00"},
        {"action": "create", "title": "t", "items": [{"day": "../agent-tokens", "title": "x"}]},
        {"action": "create", "title": "t", "items": [{"day": "2026-12-01", "title": "x", "start_time": "8:00"}]},
        {"action": "create", "title": "t", "phases": [{"name": "W", "start_date": "2026-12-01", "end_date": "1/12"}]},
        {"action": "shift", "plan_id": 3, "days": 7, "from_day": "today"},
        {"action": "finish", "plan_id": 3, "outcome": "achieved", "closed_on": "2026-12-01T00:00:00"},
        {"action": "check_in", "plan_id": 3, "decision": "continue", "day": "2026/12/01"},
        {"action": "create", "title": "t", "items": [{"day": 20261201, "title": "x"}]},
        {"action": "create", "title": "t", "phases": [{"name": "W", "start_date": None, "end_date": "2026-12-06"}]},
    ],
)
async def test_bad_days_and_times_raise_before_any_request(kwargs):
    calls = _install(_ok())
    with pytest.raises(ValueError):
        await avery_plans(**kwargs)
    assert calls == []


async def test_unknown_action_is_rejected():
    with pytest.raises(ValueError, match="Valid actions"):
        await avery_plans(action="pause", plan_id=3)


# ---------------------------------------------------------- avery_plan_items


async def test_plan_items_create_one():
    calls = _install(_ok([{"id": 9}], 201))
    await avery_plan_items(
        action="create", plan_id=3, day="2026-12-02", title="3K 基准测试",
        label="测试跑", start_time="08:15", duration_minutes=30,
    )
    assert calls[0][:2] == ("POST", "/api/plans/3/items")
    assert calls[0][3] == {
        "day": "2026-12-02", "title": "3K 基准测试", "label": "测试跑",
        "start_time": "08:15", "duration_minutes": 30,
    }


async def test_plan_items_create_many():
    calls = _install(_ok([], 201))
    batch = [{"day": "2026-12-03", "title": "力量 B"}, {"day": "2026-12-05", "kind": "rest"}]
    await avery_plan_items(action="create", plan_id=3, items=batch)
    assert calls[0][3] == batch


async def test_plan_items_update_and_clear():
    calls = _install(_ok({"id": 9}))
    await avery_plan_items(action="update", item_id=9, result="21:40", skipped=False, clear=["start_time"])
    assert calls[0][:2] == ("PATCH", "/api/plan-items/9")
    assert calls[0][3] == {"result": "21:40", "skipped": False, "start_time": None}


async def test_plan_items_delete():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_plan_items(action="delete", item_id=9)
    assert calls[0][:2] == ("DELETE", "/api/plan-items/9")
    assert result == {"deleted": 9}


async def test_plan_items_require_ids_and_valid_values():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="plan_id"):
        await avery_plan_items(action="create", day="2026-12-02", title="t")
    with pytest.raises(ValueError, match="day"):
        await avery_plan_items(action="create", plan_id=3, title="t")
    with pytest.raises(ValueError, match="item_id"):
        await avery_plan_items(action="update", result="x")
    with pytest.raises(ValueError, match="item_id"):
        await avery_plan_items(action="delete")
    with pytest.raises(ValueError):
        await avery_plan_items(action="update", item_id=9, day="../../api/auth/me")
    with pytest.raises(ValueError):
        await avery_plan_items(action="update", item_id=9, clear=["title"])
    with pytest.raises(ValueError):
        await avery_plan_items(action="create", plan_id=3, items=[{"day": "2026-12-02", "start_time": "25:00"}])
    assert calls == []
