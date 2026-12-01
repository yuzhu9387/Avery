"""avery_calendar and avery_analytics against a mocked Avery HTTP layer."""

import httpx
import pytest

from mcp_server.tools.analytics import avery_analytics, avery_calendar
from tests.mcp_helpers import _install


# -- avery_calendar -----------------------------------------------------------


async def test_week_takes_any_day_in_that_week():
    calls = _install(lambda r: httpx.Response(200, json={"days": []}))
    await avery_calendar(action="week", any_day="2026-08-19")
    assert calls[0][0] == "GET"
    assert calls[0][1] == "/api/weeks/2026-08-19"


async def test_month_takes_a_month_key():
    calls = _install(lambda r: httpx.Response(200, json={"days": []}))
    await avery_calendar(action="month", month="2026-08")
    assert calls[0][0] == "GET"
    assert calls[0][1] == "/api/months/2026-08"


async def test_calendar_week_requires_any_day_before_any_http_call():
    calls = _install(lambda r: httpx.Response(200, json={"days": []}))
    with pytest.raises(ValueError, match="any_day"):
        await avery_calendar(action="week")
    assert calls == []


async def test_calendar_month_requires_month_before_any_http_call():
    calls = _install(lambda r: httpx.Response(200, json={"days": []}))
    with pytest.raises(ValueError, match="month"):
        await avery_calendar(action="month")
    assert calls == []


async def test_calendar_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json={}))
    with pytest.raises(ValueError, match="unknown action 'day' for avery_calendar"):
        await avery_calendar(action="day")
    assert calls == []


# -- avery_analytics ------------------------------------------------------------


async def test_evaluate_posts_the_period():
    calls = _install(lambda r: httpx.Response(200, json={"groups": []}))
    await avery_analytics(
        action="evaluate",
        period_start="2026-08-01T00:00:00",
        period_end="2026-09-01T00:00:00",
    )
    assert calls[0][0] == "POST"
    assert calls[0][1] == "/api/analytics/evaluate"
    assert calls[0][3] == {
        "period_start": "2026-08-01T00:00:00",
        "period_end": "2026-09-01T00:00:00",
    }
    assert "rule_id" not in calls[0][3]


async def test_evaluate_passes_rule_id_when_given():
    calls = _install(lambda r: httpx.Response(200, json={"groups": []}))
    await avery_analytics(
        action="evaluate",
        period_start="2026-08-01T00:00:00",
        period_end="2026-09-01T00:00:00",
        rule_id=7,
    )
    assert calls[0][3] == {
        "period_start": "2026-08-01T00:00:00",
        "period_end": "2026-09-01T00:00:00",
        "rule_id": 7,
    }


async def test_evaluate_requires_period_start_and_period_end_before_any_http_call():
    calls = _install(lambda r: httpx.Response(200, json={}))
    with pytest.raises(ValueError, match="period_start"):
        await avery_analytics(action="evaluate", period_end="2026-09-01T00:00:00")
    assert calls == []

    with pytest.raises(ValueError, match="period_end"):
        await avery_analytics(action="evaluate", period_start="2026-08-01T00:00:00")
    assert calls == []


async def test_evaluate_rejects_a_timezone_suffix_on_period_start():
    calls = _install(lambda r: httpx.Response(200, json={}))
    with pytest.raises(ValueError, match="timezone offset"):
        await avery_analytics(
            action="evaluate",
            period_start="2026-08-01T00:00:00Z",
            period_end="2026-09-01T00:00:00",
        )
    assert calls == []


async def test_evaluate_rejects_a_timezone_suffix_on_period_end():
    calls = _install(lambda r: httpx.Response(200, json={}))
    with pytest.raises(ValueError, match="timezone offset"):
        await avery_analytics(
            action="evaluate",
            period_start="2026-08-01T00:00:00",
            period_end="2026-09-01T00:00:00+08:00",
        )
    assert calls == []


async def test_analytics_unknown_action_lists_the_valid_ones_without_calling_avery():
    calls = _install(lambda r: httpx.Response(200, json={}))
    with pytest.raises(ValueError, match="unknown action 'compute' for avery_analytics"):
        await avery_analytics(action="compute")
    assert calls == []
