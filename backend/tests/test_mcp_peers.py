"""The agent-facing tools describe tasks and events as peers: no task cards, no
`kind`, and moving unfinished to-dos is a task operation."""

import inspect

import httpx
import pytest

from mcp_server.shared import mcp
from mcp_server.tools.events import avery_events
from mcp_server.tools.tasks import avery_tasks
from mcp_server.tools.today import avery_today
from tests.mcp_helpers import _install


def test_events_tool_has_no_kind_param():
    assert "kind" not in inspect.signature(avery_events).parameters


def test_no_agent_text_mentions_task_cards():
    for text in (mcp.instructions, avery_events.__doc__, avery_tasks.__doc__, avery_today.__doc__):
        assert "task card" not in text.lower()
        assert 'kind="task"' not in text


async def test_events_create_never_sends_kind():
    calls = _install(lambda r: httpx.Response(201, json={"id": 1}))
    await avery_events(
        action="create", title="Meet Ana", start_at="2026-12-03T09:00:00", end_at="2026-12-03T10:00:00"
    )
    assert "kind" not in calls[0][3]


async def test_roll_over_names_re_plan():
    _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="re_plan"):
        await avery_events(action="roll_over")


async def test_today_works_on_events_without_kind():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/events":
            return httpx.Response(200, json=[{
                "id": 1, "task_id": None, "title": "Standup",
                "start_at": "2026-12-02T09:00:00", "end_at": "2026-12-02T09:15:00",
                "tag_ids": [], "completed_at": None, "source": "manual",
                "routine_block_id": None, "external_id": None, "all_day": False, "notes": "",
            }])
        return httpx.Response(200, json=[])

    _install(handler)
    result = await avery_today(date="2026-12-02")
    assert result["schedule"][0]["title"] == "Standup"
    assert "kind" not in result["schedule"][0]


async def test_tasks_tool_plans_a_task():
    calls = _install(lambda r: httpx.Response(201, json={"id": 3}))
    await avery_tasks(action="create", name="Fill form", planned_date="2026-12-03", planned_time="14:30")
    body = calls[0][3]
    assert body["planned_date"] == "2026-12-03"
    assert body["planned_time"] == "14:30:00"
    assert "is_floating" not in body


async def test_tasks_tool_rejects_a_bad_planned_time():
    _install(lambda r: httpx.Response(201, json={}))
    with pytest.raises(ValueError, match="planned_time"):
        await avery_tasks(action="create", name="x", planned_date="2026-12-03", planned_time="2pm")


async def test_tasks_tool_re_plan():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    await avery_tasks(action="re_plan", task_ids=[1, 2], to_date="2026-12-03")
    assert calls[0][:2] == ("POST", "/api/tasks/re-plan")
    assert calls[0][3] == {"task_ids": [1, 2], "to_date": "2026-12-03"}


def test_tasks_tool_has_no_is_floating_param():
    assert "is_floating" not in inspect.signature(avery_tasks).parameters


async def test_today_splits_today_and_overdue_by_planned_date():
    task = lambda i, name, **kw: {
        "id": i, "name": name, "tag_ids": [], "notes": "", "status": "todo", "due_date": None,
        "est_minutes": None, "priority": "normal", "planned_date": None, "planned_time": None,
        "created_at": "2026-11-01T00:00:00", "completed_at": None, **kw,
    }
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/events":
            return httpx.Response(200, json=[])
        params = dict(request.url.params)
        if params.get("planned_from") == "2026-12-02":
            return httpx.Response(200, json=[task(1, "Form", planned_date="2026-12-02", due_date="2026-12-01")])
        if params.get("overdue_on") == "2026-12-02":
            return httpx.Response(200, json=[task(2, "Late", planned_date="2026-11-28")])
        return httpx.Response(200, json=[task(1, "Form", planned_date="2026-12-02", due_date="2026-12-01"),
                                         task(2, "Late", planned_date="2026-11-28"), task(3, "Loose")])

    _install(handler)
    result = await avery_today(date="2026-12-02")
    assert [t["name"] for t in result["tasks_today"]] == ["Form"]
    assert result["tasks_today"][0]["past_due"] is True
    assert [t["name"] for t in result["overdue"]] == ["Late"]
    assert result["overdue"][0]["planned_date"] == "2026-11-28"
    assert len(result["open_tasks"]) == 3


def test_instructions_describe_peers():
    assert "planned_date" in mcp.instructions
