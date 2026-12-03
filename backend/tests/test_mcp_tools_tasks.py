"""avery_tasks against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.tasks import avery_tasks
from tests.mcp_helpers import _install


def _task(**over) -> dict:
    base = {
        "id": 1, "name": "Renew passport", "tag_ids": [], "notes": "",
        "status": "todo", "due_date": None, "est_minutes": None,
        "priority": "normal",
    }
    base.update(over)
    return base


async def test_list_defaults_to_excluding_archived():
    calls = _install(lambda r: httpx.Response(200, json=[_task()]))
    await avery_tasks(action="list")
    assert calls[0][:2] == ("GET", "/api/tasks")
    # A repeating to-do lists once by default.
    assert calls[0][2] == {"collapse_series": "true"}


async def test_list_passes_include_archived_as_params():
    calls = _install(lambda r: httpx.Response(200, json=[_task()]))
    await avery_tasks(action="list", include_archived=True)
    assert calls[0][:2] == ("GET", "/api/tasks")
    assert calls[0][2] == {"include_archived": "true", "collapse_series": "true"}


async def test_list_all_occurrences_turns_off_series_collapsing():
    calls = _install(lambda r: httpx.Response(200, json=[_task()]))
    await avery_tasks(action="list", all_occurrences=True)
    assert calls[0][2] == {"collapse_series": "false"}


async def test_get_hits_the_task_route():
    calls = _install(lambda r: httpx.Response(200, json=_task()))
    await avery_tasks(action="get", task_id=1)
    assert calls[0][:2] == ("GET", "/api/tasks/1")


async def test_create_sends_the_name():
    calls = _install(lambda r: httpx.Response(201, json=_task()))
    await avery_tasks(action="create", name="Renew passport", due_date="2026-08-20")
    assert calls[0][:2] == ("POST", "/api/tasks")
    assert calls[0][3] == {"name": "Renew passport", "due_date": "2026-08-20"}


async def test_update_omits_unset_fields():
    calls = _install(lambda r: httpx.Response(200, json=_task(status="done")))
    await avery_tasks(action="update", task_id=1, status="done")
    assert calls[0][:2] == ("PATCH", "/api/tasks/1")
    assert calls[0][3] == {"status": "done"}


async def test_archive_uses_delete_and_reports_archived_not_deleted():
    """Avery has no hard delete for tasks: DELETE /api/tasks/{id} archives and
    returns the row. Reporting it as "deleted" would be a lie the model relays
    to the user."""
    calls = _install(lambda r: httpx.Response(200, json=_task(status="archived")))
    result = await avery_tasks(action="archive", task_id=1)
    assert calls[0][:2] == ("DELETE", "/api/tasks/1")
    assert result == {"archived": 1}


async def test_delete_is_not_a_valid_action():
    """The API cannot hard-delete a task, so the tool must not offer an action
    that implies it can."""
    calls = _install(lambda r: httpx.Response(200, json=_task()))
    with pytest.raises(ValueError, match="unknown action 'delete'"):
        await avery_tasks(action="delete", task_id=1)
    assert calls == []


async def test_stats_hits_the_stats_route():
    calls = _install(lambda r: httpx.Response(200, json={"week_minutes": 0}))
    await avery_tasks(action="stats", task_id=1)
    assert calls[0][:2] == ("GET", "/api/tasks/1/stats")


async def test_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'destroy'"):
        await avery_tasks(action="destroy")
    assert calls == []


async def test_get_requires_task_id():
    _install(lambda r: httpx.Response(200, json=_task()))
    with pytest.raises(ValueError, match="task_id"):
        await avery_tasks(action="get")


async def test_create_passes_custom_fields_through():
    calls = _install(lambda r: httpx.Response(201, json=_task()))
    await avery_tasks(action="create", name="X", custom_fields={"3": "o_ab", "4": None})
    assert calls[0][3] == {"name": "X", "custom_fields": {"3": "o_ab", "4": None}}


async def test_update_passes_custom_fields_through():
    calls = _install(lambda r: httpx.Response(200, json=_task()))
    await avery_tasks(action="update", task_id=1, custom_fields={"3": None})
    assert calls[0][:2] == ("PATCH", "/api/tasks/1")
    assert calls[0][3] == {"custom_fields": {"3": None}}


async def test_custom_fields_absent_when_not_given():
    calls = _install(lambda r: httpx.Response(200, json=_task()))
    await avery_tasks(action="update", task_id=1, status="done")
    assert "custom_fields" not in calls[0][3]


async def test_fields_action_lists_visible_definitions():
    defs = [
        {"id": 3, "name": "Stage", "type": "select", "sort_order": 0, "hidden": False,
         "created_at": "x", "options": [
             {"id": "o_ab", "name": "Open", "color": "red", "hidden": False},
             {"id": "o_cd", "name": "Old", "color": "blue", "hidden": True}]},
        {"id": 4, "name": "Secret", "type": "text", "sort_order": 1, "hidden": True,
         "created_at": "x", "options": []},
        {"id": 5, "name": "Notes", "type": "text", "sort_order": 2, "hidden": False,
         "created_at": "x", "options": []},
    ]
    calls = _install(lambda r: httpx.Response(200, json=defs))
    result = await avery_tasks(action="fields")
    assert calls[0][:2] == ("GET", "/api/task-fields")
    assert result == [
        {"id": 3, "name": "Stage", "type": "select",
         "options": [{"id": "o_ab", "name": "Open"}]},
        {"id": 5, "name": "Notes", "type": "text", "options": []},
    ]


async def test_fields_action_issues_no_body_and_no_params():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    await avery_tasks(action="fields")
    assert calls[0][2] == {}
    assert calls[0][3] is None
