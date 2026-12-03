"""avery_plans and avery_plan_tasks against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.plans import avery_plan_tasks, avery_plans
from tests.mcp_helpers import _install


def _ok(body=None, status=200):
    return lambda r: httpx.Response(status, json=body if body is not None else {})


# --------------------------------------------------------------- avery_plans


async def test_create_sends_goals_criteria_phases_and_tasks():
    calls = _install(_ok({"id": 1}, 201))
    await avery_plans(
        action="create",
        title="马拉松备赛",
        description="3/28 完成第一个全马",
        goals=["全马完赛", {"text": "每周跑三次", "level": 2}],
        start_date="2026-12-01",
        end_date="2027-03-28",
        tag_ids=[7],
        criteria=["全程不走路完赛", {"text": "用时 5 小时以内"}],
        phases=[{"name": "W01", "theme": "建立基准", "start_date": "2026-12-01", "end_date": "2026-12-06"}],
        tasks=[{"day": "2026-12-01", "title": "轻松跑 3 km", "notes": "可聊天强度", "time": "08:15", "minutes": 40}],
    )
    assert calls[0][:2] == ("POST", "/api/plans")
    assert calls[0][3] == {
        "title": "马拉松备赛",
        "description": "3/28 完成第一个全马",
        "goals": [{"text": "全马完赛", "level": 1}, {"text": "每周跑三次", "level": 2}],
        "start_date": "2026-12-01",
        "end_date": "2027-03-28",
        "tag_ids": [7],
        "criteria": [{"text": "全程不走路完赛"}, {"text": "用时 5 小时以内"}],
        "phases": [{"name": "W01", "theme": "建立基准", "start_date": "2026-12-01", "end_date": "2026-12-06"}],
        "tasks": [{"day": "2026-12-01", "title": "轻松跑 3 km", "notes": "可聊天强度", "time": "08:15", "minutes": 40}],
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
    await avery_plans(action="update", plan_id=3, retro="下次早点开始。", goals=["跑进 4:30"])
    assert calls[-1][:2] == ("PATCH", "/api/plans/3")
    assert calls[-1][3] == {"retro": "下次早点开始。", "goals": [{"text": "跑进 4:30", "level": 1}]}

    calls = _install(_ok({"tasks_archived": 2}))
    result = await avery_plans(action="delete", plan_id=3)
    assert calls[-1][:2] == ("DELETE", "/api/plans/3")
    assert result == {"tasks_archived": 2}


async def test_single_plan_actions_require_plan_id():
    calls = _install(_ok())
    for action in ("get", "update", "delete", "start", "check_in", "finish", "reopen"):
        with pytest.raises(ValueError, match="plan_id"):
            await avery_plans(action=action)
    assert calls == []


@pytest.mark.parametrize("action", ["shift", "schedule"])
async def test_shift_and_schedule_are_gone(action):
    calls = _install(_ok())
    with pytest.raises(ValueError, match="Valid actions"):
        await avery_plans(action=action, plan_id=3)
    assert calls == []


async def test_removed_fields_are_not_parameters():
    for name in ("day_notes", "default_start_time", "default_minutes", "task_ids"):
        with pytest.raises(TypeError):
            await avery_plans(action="create", title="t", **{name: None})
    with pytest.raises(TypeError):
        await avery_plan_tasks(action="update", task_id=9, result="21:40")


async def test_clear_sends_explicit_nulls():
    calls = _install(_ok({"id": 3}))
    await avery_plans(action="update", plan_id=3, clear=["end_date", "start_date"])
    assert calls[0][3] == {"end_date": None, "start_date": None}


async def test_clear_rejects_unknown_field_before_any_request():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="title"):
        await avery_plans(action="update", plan_id=3, clear=["title"])
    with pytest.raises(ValueError, match="default_start_time"):
        await avery_plans(action="update", plan_id=3, clear=["default_start_time"])
    with pytest.raises(ValueError, match="end_date"):
        await avery_plans(action="update", plan_id=3, end_date="2027-04-01", clear=["end_date"])
    assert calls == []


async def test_start_finish_reopen_post_to_their_routes():
    calls = _install(_ok({"id": 3}))
    await avery_plans(action="start", plan_id=3)
    assert calls[-1][:2] == ("POST", "/api/plans/3/start")

    grades = [{"id": "a1b2c3d4", "result": "met", "actual": "4:48"}]
    await avery_plans(action="finish", plan_id=3, outcome="achieved", criteria=grades, retro="r", closed_on="2027-03-28")
    assert calls[-1][:2] == ("POST", "/api/plans/3/finish")
    assert calls[-1][3] == {"outcome": "achieved", "criteria": grades, "retro": "r", "closed_on": "2027-03-28"}

    await avery_plans(action="reopen", plan_id=3)
    assert calls[-1][:2] == ("POST", "/api/plans/3/reopen")


async def test_finish_requires_an_outcome():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="outcome"):
        await avery_plans(action="finish", plan_id=3)
    assert calls == []


async def test_check_in_actions():
    calls = _install(_ok({"id": 5}, 201))
    await avery_plans(action="check_in", plan_id=1, note="这周都完成了。", decision="continue")
    assert calls[-1][:2] == ("POST", "/api/plans/1/checkins")
    assert calls[-1][3] == {"note": "这周都完成了。", "decision": "continue"}

    await avery_plans(action="check_in", plan_id=1, kind="review", decision="adjust", day="2026-12-06")
    assert calls[-1][3] == {"kind": "review", "decision": "adjust", "day": "2026-12-06"}

    await avery_plans(action="check_in", plan_id=1, kind="log", note="轻松跑 8 km，52:10", day="2026-12-01")
    assert calls[-1][3] == {"kind": "log", "note": "轻松跑 8 km，52:10", "day": "2026-12-01"}

    calls = _install(_ok({"id": 5}))
    await avery_plans(action="update_check_in", checkin_id=5, note="改一下。", day="2026-12-02")
    assert calls[-1][:2] == ("PATCH", "/api/plan-checkins/5")
    assert calls[-1][3] == {"note": "改一下。", "day": "2026-12-02"}

    calls = _install(lambda r: httpx.Response(204))
    result = await avery_plans(action="delete_check_in", checkin_id=5)
    assert calls[-1][:2] == ("DELETE", "/api/plan-checkins/5")
    assert result == {"deleted": 5}


async def test_check_in_requires_a_decision():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="decision"):
        await avery_plans(action="check_in", plan_id=1)
    with pytest.raises(ValueError, match="decision"):
        await avery_plans(action="check_in", plan_id=1, kind="review", note="x")
    with pytest.raises(ValueError, match="checkin_id"):
        await avery_plans(action="update_check_in", note="x")
    assert calls == []


async def test_a_log_entry_takes_a_note_and_no_decision():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="note"):
        await avery_plans(action="check_in", plan_id=1, kind="log")
    with pytest.raises(ValueError, match="no decision"):
        await avery_plans(action="check_in", plan_id=1, kind="log", note="Ran", decision="continue")
    with pytest.raises(ValueError, match="kind"):
        await avery_plans(action="check_in", plan_id=1, kind="workout", note="Ran")
    assert calls == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"action": "create", "title": "t", "start_date": "../agent-tokens"},
        {"action": "create", "title": "t", "end_date": "2026-13-01"},
        {"action": "create", "title": "t", "tasks": [{"day": "../agent-tokens", "title": "x"}]},
        {"action": "create", "title": "t", "tasks": [{"day": "2026-12-01", "title": "x", "time": "8:00"}]},
        {"action": "create", "title": "t", "tasks": [{"day": 20261201, "title": "x"}]},
        {"action": "create", "title": "t", "phases": [{"name": "W", "start_date": "2026-12-01", "end_date": "1/12"}]},
        {"action": "create", "title": "t", "phases": [{"name": "W", "start_date": None, "end_date": "2026-12-06"}]},
        {"action": "finish", "plan_id": 3, "outcome": "achieved", "closed_on": "2026-12-01T00:00:00"},
        {"action": "check_in", "plan_id": 3, "decision": "continue", "day": "2026/12/01"},
        {"action": "update_check_in", "checkin_id": 3, "day": "../../api/auth/me"},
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


# ----------------------------------------------------------- avery_plan_tasks


async def test_plan_tasks_create_one():
    calls = _install(_ok([{"id": 9}], 201))
    await avery_plan_tasks(
        action="create", plan_id=3, day="2026-12-02", title="轻松跑 3 km", notes="可聊天强度",
        time="06:30", minutes=40,
    )
    assert calls[0][:2] == ("POST", "/api/plans/3/tasks")
    assert calls[0][3] == {
        "title": "轻松跑 3 km", "notes": "可聊天强度", "day": "2026-12-02", "time": "06:30", "minutes": 40,
    }


async def test_plan_tasks_create_many():
    calls = _install(_ok([], 201))
    batch = [{"day": "2026-12-02", "title": "a"}, {"day": "2026-12-03", "title": "b"}]
    await avery_plan_tasks(action="create", plan_id=3, tasks=batch)
    assert calls[0][3] == batch


async def test_plan_tasks_update_and_clear():
    calls = _install(_ok({"id": 9}))
    await avery_plan_tasks(action="update", task_id=9, day="2026-12-04", skipped=False, clear=["time"])
    assert calls[0][:2] == ("PATCH", "/api/plan-tasks/9")
    assert calls[0][3] == {"day": "2026-12-04", "skipped": False, "time": None}

    await avery_plan_tasks(action="update", task_id=9, clear=["day"])
    assert calls[-1][3] == {"day": None}


async def test_plan_tasks_delete():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_plan_tasks(action="delete", task_id=9)
    assert calls[0][:2] == ("DELETE", "/api/plan-tasks/9")
    assert result == {"deleted": 9}


async def test_plan_tasks_require_ids_and_valid_values():
    calls = _install(_ok())
    with pytest.raises(ValueError, match="plan_id"):
        await avery_plan_tasks(action="create", day="2026-12-02", title="t")
    with pytest.raises(ValueError, match="day"):
        await avery_plan_tasks(action="create", plan_id=3, title="t")
    with pytest.raises(ValueError, match="title"):
        await avery_plan_tasks(action="create", plan_id=3, day="2026-12-02")
    with pytest.raises(ValueError, match="task_id"):
        await avery_plan_tasks(action="update", title="x")
    with pytest.raises(ValueError, match="task_id"):
        await avery_plan_tasks(action="delete")
    with pytest.raises(ValueError):
        await avery_plan_tasks(action="update", task_id=9, day="../../api/auth/me")
    with pytest.raises(ValueError, match="title"):
        await avery_plan_tasks(action="update", task_id=9, clear=["title"])
    with pytest.raises(ValueError):
        await avery_plan_tasks(action="create", plan_id=3, tasks=[{"day": "2026-12-02", "time": "25:00"}])
    assert calls == []


async def test_plan_tasks_link_and_unlink_existing_todos():
    calls = _install(_ok([]))
    await avery_plan_tasks(action="link", plan_id=4, task_ids=[67, 68, 116])
    assert calls[-1][:2] == ("POST", "/api/plans/4/tasks/link")
    assert calls[-1][3] == {"task_ids": [67, 68, 116]}

    calls = _install(_ok({"unlinked": [68]}))
    await avery_plan_tasks(action="unlink", plan_id=4, task_ids=[68])
    assert calls[-1][:2] == ("POST", "/api/plans/4/tasks/unlink")
    assert calls[-1][3] == {"task_ids": [68]}


@pytest.mark.parametrize("kwargs", [{"task_ids": [1]}, {"plan_id": 4}])
async def test_plan_tasks_link_needs_a_plan_and_task_ids(kwargs):
    calls = _install(_ok())
    with pytest.raises(ValueError):
        await avery_plan_tasks(action="link", **kwargs)
    assert calls == []
