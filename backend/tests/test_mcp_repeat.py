"""avery_events and avery_tasks: the `repeat` and `scope` parameters and the
`series` action, against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.events import avery_events
from mcp_server.tools.tasks import avery_tasks
from tests.mcp_helpers import _install

EVENT = {"id": 5, "title": "Standup", "repeat_rule_id": 9}
TASK = {"id": 7, "name": "Water", "repeat_rule_id": 9}
CHANGE = {"rule": {"id": 9, "freq": "weekly"}, "item_id": 5}


# ------------------------------------------------------------------- avery_events


async def test_event_create_passes_repeat():
    calls = _install(lambda r: httpx.Response(201, json=EVENT))
    await avery_events(
        action="create", title="Standup",
        start_at="2026-12-07T09:00:00", end_at="2026-12-07T09:15:00",
        repeat={"freq": "weekly", "weekdays": [1, 3, 5]},
    )
    assert calls[0][3]["repeat"] == {"freq": "weekly", "weekdays": [1, 3, 5]}


async def test_event_update_passes_scope_as_query():
    calls = _install(lambda r: httpx.Response(200, json=EVENT))
    await avery_events(action="update", event_id=5, title="Sync", scope="all")
    method, path, params, body = calls[0]
    assert (method, path, params, body) == ("PATCH", "/api/events/5", {"scope": "all"}, {"title": "Sync"})


async def test_event_update_without_scope_sends_none():
    calls = _install(lambda r: httpx.Response(200, json=EVENT))
    await avery_events(action="update", event_id=5, title="Sync")
    assert calls[0][2] == {}


async def test_event_delete_passes_scope():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_events(action="delete", event_id=5, scope="following")
    assert calls[0][:3] == ("DELETE", "/api/events/5", {"scope": "following"})
    assert result == {"deleted": 5, "scope": "following"}


async def test_event_update_with_repeat_puts_rule():
    calls = _install(lambda r: httpx.Response(200, json=CHANGE))
    result = await avery_events(action="update", event_id=5, repeat={"freq": "weekly", "weekdays": [2]})
    assert calls[0][:2] == ("PUT", "/api/events/5/repeat")
    assert calls[0][3] == {"repeat": {"freq": "weekly", "weekdays": [2]}}
    assert result == CHANGE


async def test_event_update_with_fields_and_repeat_does_both():
    def handler(request):
        return httpx.Response(200, json=CHANGE if request.method == "PUT" else EVENT)

    calls = _install(handler)
    result = await avery_events(
        action="update", event_id=5, title="Sync", scope="all", repeat={"freq": "daily"}
    )
    assert [c[:2] for c in calls] == [("PATCH", "/api/events/5"), ("PUT", "/api/events/5/repeat")]
    assert result == {"event": EVENT, "repeat": CHANGE}


async def test_event_repeat_none_stops_series():
    calls = _install(lambda r: httpx.Response(200, json={"rule": None, "item_id": 5}))
    await avery_events(action="update", event_id=5, repeat={"freq": "none"})
    assert calls[0][3] == {"repeat": None}


async def test_event_series_action():
    calls = _install(lambda r: httpx.Response(200, json={"rule": None, "upcoming": [], "past": []}))
    await avery_events(action="series", event_id=5)
    assert calls[0][:2] == ("GET", "/api/events/5/series")


@pytest.mark.parametrize("kwargs", [{"scope": "everything"}, {"repeat": {"freq": "yearly"}}, {"repeat": {}}])
async def test_event_bad_scope_or_repeat_is_rejected(kwargs):
    calls = _install(lambda r: httpx.Response(200, json=EVENT))
    with pytest.raises(ValueError):
        await avery_events(action="update", event_id=5, title="x", **kwargs)
    assert calls == []


# -------------------------------------------------------------------- avery_tasks


async def test_task_create_passes_repeat():
    calls = _install(lambda r: httpx.Response(201, json=TASK))
    await avery_tasks(
        action="create", name="Water", planned_date="2026-12-07",
        repeat={"freq": "daily", "interval": 2, "until": "2027-01-31"},
    )
    assert calls[0][3]["repeat"] == {"freq": "daily", "interval": 2, "until": "2027-01-31"}


async def test_task_update_passes_scope_as_query():
    calls = _install(lambda r: httpx.Response(200, json=TASK))
    await avery_tasks(action="update", task_id=7, name="Water the plants", scope="following")
    assert calls[0][:3] == ("PATCH", "/api/tasks/7", {"scope": "following"})


async def test_task_archive_passes_scope():
    calls = _install(lambda r: httpx.Response(200, json={**TASK, "status": "archived"}))
    result = await avery_tasks(action="archive", task_id=7, scope="all")
    assert calls[0][:3] == ("DELETE", "/api/tasks/7", {"scope": "all"})
    assert result == {"archived": 7, "scope": "all"}


async def test_task_update_with_repeat_puts_rule():
    calls = _install(lambda r: httpx.Response(200, json=CHANGE))
    await avery_tasks(action="update", task_id=7, repeat={"freq": "monthly", "month_day": 31})
    assert calls[0][:2] == ("PUT", "/api/tasks/7/repeat")
    assert calls[0][3] == {"repeat": {"freq": "monthly", "month_day": 31}}


async def test_task_repeat_none_stops_series():
    calls = _install(lambda r: httpx.Response(200, json={"rule": None, "item_id": 7}))
    await avery_tasks(action="update", task_id=7, repeat={"freq": "none"})
    assert calls[0][3] == {"repeat": None}


async def test_task_series_action():
    calls = _install(lambda r: httpx.Response(200, json={"rule": None, "upcoming": [], "past": []}))
    await avery_tasks(action="series", task_id=7)
    assert calls[0][:2] == ("GET", "/api/tasks/7/series")


async def test_task_bad_scope_is_rejected():
    calls = _install(lambda r: httpx.Response(200, json=TASK))
    with pytest.raises(ValueError, match="scope"):
        await avery_tasks(action="archive", task_id=7, scope="some")
    assert calls == []


def test_docstrings_explain_repeat_and_scope():
    for tool in (avery_events, avery_tasks):
        doc = tool.__doc__
        assert "repeat" in doc and "scope" in doc
        assert "following" in doc and "all" in doc
