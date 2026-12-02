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
