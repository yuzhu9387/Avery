"""avery_reminders and avery_reports against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.reminders import avery_reminders
from mcp_server.tools.reports import avery_reports
from tests.mcp_helpers import _install


def _reminder(**over) -> dict:
    base = {
        "id": 1, "task_id": 4, "event_id": None, "remind_at": "2026-08-19T09:00:00",
        "offset_minutes": None, "channel": "inapp", "sent_at": None, "read_at": None,
        "dismissed_at": None,
    }
    base.update(over)
    return base


def _report(**over) -> dict:
    base = {
        "id": 3, "period_start": "2026-08-01", "period_end": "2026-08-31",
        "rule_id": 1,
        "rule": {
            "id": 1, "name": "6:3:1",
            "groups": [{"key": "work", "label": "Work", "ratio": 6, "tag_ids": [2]}],
            "tolerance": 0.2, "exclude_tag_ids": [], "effective_from": "2026-01-01",
            "effective_to": None, "note": "", "created_at": "2026-01-01T00:00:00",
        },
        "metrics": {"total_minutes": 100},
        "narrative": "Narrative generation arrives with the agent layer.",
        "created_at": "2026-08-31T00:00:00",
    }
    base.update(over)
    return base


# -- avery_reminders ---------------------------------------------------------


async def test_reminders_list_hits_the_reminders_route_with_no_params():
    calls = _install(lambda r: httpx.Response(200, json=[_reminder()]))
    await avery_reminders(action="list")
    assert calls[0][:2] == ("GET", "/api/reminders")
    assert calls[0][2] == {}


async def test_reminders_list_passes_task_id_and_pending_only_as_params():
    calls = _install(lambda r: httpx.Response(200, json=[_reminder()]))
    await avery_reminders(action="list", task_id=4, pending_only=True)
    assert calls[0][:2] == ("GET", "/api/reminders")
    assert calls[0][2] == {"task_id": "4", "pending_only": "true"}


async def test_reminders_get_requires_reminder_id():
    _install(lambda r: httpx.Response(200, json=_reminder()))
    with pytest.raises(ValueError, match="reminder_id"):
        await avery_reminders(action="get")


async def test_reminder_create_requires_a_task_and_naive_time():
    calls = _install(lambda r: httpx.Response(201, json=_reminder()))
    await avery_reminders(action="create", task_id=4, remind_at="2026-08-19T09:00:00")
    assert calls[0][:2] == ("POST", "/api/reminders")
    assert calls[0][3] == {"task_id": 4, "remind_at": "2026-08-19T09:00:00"}


async def test_reminder_create_on_an_event_with_offset():
    calls = _install(lambda r: httpx.Response(201, json=_reminder(task_id=None, event_id=9)))
    await avery_reminders(action="create", event_id=9, offset_minutes=15)
    assert calls[0][:2] == ("POST", "/api/reminders")
    assert calls[0][3] == {"event_id": 9, "offset_minutes": 15}


async def test_reminder_create_needs_exactly_one_target():
    calls = _install(lambda r: httpx.Response(201, json=_reminder()))
    with pytest.raises(ValueError, match="exactly one of task_id or event_id"):
        await avery_reminders(action="create", remind_at="2026-08-19T09:00:00")
    with pytest.raises(ValueError, match="exactly one of task_id or event_id"):
        await avery_reminders(action="create", task_id=4, event_id=9, offset_minutes=5)
    assert calls == []


async def test_reminder_create_needs_exactly_one_time():
    calls = _install(lambda r: httpx.Response(201, json=_reminder()))
    with pytest.raises(ValueError, match="exactly one of remind_at or offset_minutes"):
        await avery_reminders(
            action="create", task_id=4, remind_at="2026-08-19T09:00:00", offset_minutes=5
        )
    assert calls == []


async def test_reminders_list_filters_by_event():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    await avery_reminders(action="list", event_id=9)
    assert calls[0][2] == {"event_id": "9"}


async def test_reminder_update_offset_and_read():
    calls = _install(lambda r: httpx.Response(200, json=_reminder()))
    await avery_reminders(action="update", reminder_id=1, offset_minutes=30, read=True)
    assert calls[0][:2] == ("PATCH", "/api/reminders/1")
    assert calls[0][3] == {"offset_minutes": 30, "read": True}


async def test_reminder_update_rejects_remind_at_with_offset():
    calls = _install(lambda r: httpx.Response(200, json=_reminder()))
    with pytest.raises(ValueError, match="mutually exclusive"):
        await avery_reminders(
            action="update", reminder_id=1, remind_at="2026-08-19T09:00:00", offset_minutes=5
        )
    assert calls == []


def test_reminders_tool_describes_event_targets_and_in_app_delivery():
    doc = avery_reminders.__doc__
    assert "event_id" in doc
    assert "offset_minutes" in doc
    assert "every minute" in doc
    assert "every 15 minutes" not in doc
    assert "no event_id" not in doc


async def test_reminder_create_requires_remind_at_before_any_http_call():
    calls = _install(lambda r: httpx.Response(201, json=_reminder()))
    with pytest.raises(ValueError, match="remind_at"):
        await avery_reminders(action="create", task_id=4)
    assert calls == []


async def test_reminder_create_rejects_a_timezone_suffix_on_remind_at():
    calls = _install(lambda r: httpx.Response(201, json=_reminder()))
    with pytest.raises(ValueError, match="timezone offset"):
        await avery_reminders(
            action="create", task_id=4, remind_at="2026-08-19T09:00:00+08:00"
        )
    assert calls == []


async def test_reminder_update_rejects_a_timezone_suffix_on_dismissed_at():
    """dismissed_at is just as much a naive-local datetime as remind_at -- a
    tz-suffixed value here would silently shift when it's considered
    dismissed, so this must be checked too, not just remind_at."""
    calls = _install(lambda r: httpx.Response(200, json=_reminder()))
    with pytest.raises(ValueError, match="timezone offset"):
        await avery_reminders(
            action="update", reminder_id=1, dismissed_at="2026-08-19T09:00:00Z"
        )
    assert calls == []


async def test_reminder_update_omits_unset_fields():
    calls = _install(lambda r: httpx.Response(200, json=_reminder(channel="lark")))
    await avery_reminders(action="update", reminder_id=1, channel="lark")
    assert calls[0][:2] == ("PATCH", "/api/reminders/1")
    assert calls[0][3] == {"channel": "lark"}


async def test_reminder_update_not_mentioning_dismissal_sends_no_dismissed_at_key():
    """Omitting dismissed_at (and clear_dismissed) must leave an existing
    dismissal alone -- the body must not carry the key at all, not even as
    null, or Avery's exclude_unset semantics would treat it as "leave
    untouched" only by accident of value rather than by the key's absence."""
    calls = _install(lambda r: httpx.Response(200, json=_reminder(channel="lark")))
    await avery_reminders(action="update", reminder_id=1, channel="lark")
    assert calls[0][:2] == ("PATCH", "/api/reminders/1")
    assert "dismissed_at" not in calls[0][3]


async def test_reminder_update_clear_dismissed_sends_an_explicit_null():
    """clear_dismissed=True is the only way to un-dismiss a reminder: the
    backend's ReminderUpdate schema deliberately allows an explicit
    dismissed_at=null (unlike every other field on it) so a client can clear
    a dismissal, and this is the one case where the tool must send that key
    present-and-null instead of omitting it."""
    calls = _install(lambda r: httpx.Response(200, json=_reminder(dismissed_at=None)))
    await avery_reminders(action="update", reminder_id=1, clear_dismissed=True)
    assert calls[0][:2] == ("PATCH", "/api/reminders/1")
    body = calls[0][3]
    assert "dismissed_at" in body
    assert body["dismissed_at"] is None


async def test_reminder_update_rejects_dismissed_at_and_clear_dismissed_together():
    calls = _install(lambda r: httpx.Response(200, json=_reminder()))
    with pytest.raises(ValueError, match="mutually exclusive"):
        await avery_reminders(
            action="update", reminder_id=1,
            dismissed_at="2026-08-19T09:00:00", clear_dismissed=True,
        )
    assert calls == []


async def test_reminder_delete_returns_a_confirmation():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_reminders(action="delete", reminder_id=1)
    assert calls[0][:2] == ("DELETE", "/api/reminders/1")
    assert result == {"deleted": 1}


async def test_reminders_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'snooze' for avery_reminders"):
        await avery_reminders(action="snooze")
    assert calls == []


# -- avery_reports ------------------------------------------------------------


async def test_reports_list_hits_the_reports_route_with_no_params():
    calls = _install(lambda r: httpx.Response(200, json=[_report()]))
    await avery_reports(action="list")
    assert calls[0][:2] == ("GET", "/api/reports")
    assert calls[0][2] == {}


async def test_reports_list_passes_month_as_a_query_param():
    calls = _install(lambda r: httpx.Response(200, json=[_report()]))
    await avery_reports(action="list", month="2026-08")
    assert calls[0][:2] == ("GET", "/api/reports")
    assert calls[0][2] == {"month": "2026-08"}


async def test_reports_get_requires_report_id():
    _install(lambda r: httpx.Response(200, json=_report()))
    with pytest.raises(ValueError, match="report_id"):
        await avery_reports(action="get")


async def test_report_run_takes_a_month_string_and_hits_the_exact_run_path():
    calls = _install(lambda r: httpx.Response(201, json=_report()))
    await avery_reports(action="run", month="2026-08")
    assert calls[0][:2] == ("POST", "/api/reports/run")
    assert calls[0][3] == {"month": "2026-08"}


async def test_report_run_requires_month_before_any_http_call():
    calls = _install(lambda r: httpx.Response(201, json=_report()))
    with pytest.raises(ValueError, match="month"):
        await avery_reports(action="run")
    assert calls == []


async def test_report_delete_returns_a_confirmation():
    calls = _install(lambda r: httpx.Response(204))
    result = await avery_reports(action="delete", report_id=3)
    assert calls[0][:2] == ("DELETE", "/api/reports/3")
    assert result == {"deleted": 3}


async def test_reports_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ValueError, match="unknown action 'edit' for avery_reports"):
        await avery_reports(action="edit")
    assert calls == []
