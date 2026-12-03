"""The three properties that keep one account's agent inside that account.

Server-side isolation is the real boundary (no route accepts a caller-supplied
user_id; cross-user reads are 404; tests/test_cross_user_isolation.py covers
it). These tests hold the MCP layer to adding no new surface on top of it.
"""

import httpx
import pytest

import mcp_server.server  # noqa: F401  -- registers every tool
from mcp_server.shared import mcp
from mcp_server.tools.analytics import avery_calendar
from mcp_server.tools.routines import avery_routines
from tests.mcp_helpers import _install

EXPECTED_TOOLS = {
    "avery_today",
    "avery_events",
    "avery_tasks",
    "avery_tags",
    "avery_routines",
    "avery_routine_blocks",
    "avery_rules",
    "avery_reminders",
    "avery_reports",
    "avery_calendar",
    "avery_analytics",
    "avery_plans",
    "avery_plan_tasks",
}

# Anything that would let a caller name an account other than the token's own,
# or reach a router that is deliberately unexposed.
FORBIDDEN_PARAM_NAMES = {
    "user_id", "userid", "user", "email", "account", "account_id",
    "owner_id", "token", "password", "workspace",
}


async def _tools():
    return await mcp.list_tools()


async def test_tool_list_is_exactly_the_designed_thirteen():
    """A new tool must be a deliberate act. This catches an accidental export
    of auth, agent_tokens, jobs or seed -- agent_tokens in particular would let
    the agent mint itself fresh credentials."""
    names = {t.name for t in await _tools()}
    assert names == EXPECTED_TOOLS


async def test_no_tool_accepts_an_account_identifier():
    """There must be nothing a model can send to name a victim. Identity comes
    only from AVERY_AGENT_TOKEN. Collect every offender rather than stopping at
    the first, so a failure names all of them at once.

    Positive control: also record every (tool, param) pair the walk actually
    visits. `offenders == []` on its own can pass vacuously -- if MCPServer ever
    changes input_schema's shape, or a tool's `properties` comes back empty,
    the inner loop simply never runs and this test goes green having
    inspected nothing. Asserting a non-trivial count, plus one specific pair
    that must be present, makes the walk itself part of what's under test.
    """
    offenders = []
    seen = []
    for tool in await _tools():
        props = (tool.input_schema or {}).get("properties", {}) or {}
        for param in props:
            seen.append((tool.name, param))
            if param.lower() in FORBIDDEN_PARAM_NAMES:
                offenders.append(f"{tool.name}.{param}")
    assert offenders == []

    # Lower bound, not the exact count (76 at the time of writing) -- this
    # must not break just because someone adds an unrelated parameter later.
    assert len(seen) > 20, (
        f"only saw {len(seen)} parameters across all tools -- the schema walk "
        f"may not be inspecting anything"
    )
    # avery_events.event_id is required by five of that tool's actions and
    # will not disappear without a deliberate decision -- a stable anchor
    # proving the walk reached a real, populated schema.
    assert ("avery_events", "event_id") in seen


async def test_client_does_not_follow_redirects():
    """follow_redirects stays off so the Authorization header can never be
    replayed to a host other than AVERY_BASE_URL."""
    from mcp_server.client import AveryClient

    client = AveryClient(base_url="http://test", token="t")
    assert client._http.follow_redirects is False
    await client.aclose()


# ---------------------------------------------------------- path traversal


# httpx normalises "../" segments at URL-parse time, so an unvalidated
# free-form string interpolated into a request path is not confined to the
# prefix it looks like it belongs to. Each of these is shaped to walk a
# request off /api/weeks, /api/months or /api/routines and onto a router
# (auth, agent-tokens, ...) that authenticates with the same Bearer token
# and was never meant to be reachable through MCP.
_TRAVERSAL_PAYLOADS = ("../agent-tokens", "../../api/auth/me", "..%2f..", "a/b")


async def test_traversal_shaped_values_are_rejected_before_any_request_is_sent():
    """Pins the Finding 1 fix: avery_calendar (week, month) and
    avery_routines (preview, materialize) all interpolate a model-supplied
    string straight into a request path. For each of them, every
    traversal-shaped payload must both raise ValueError AND cause zero HTTP
    calls -- a tool that raises only after issuing the request has already
    handed the recording (or real) transport the Authorization header, which
    is exactly the failure mode this test exists to catch. Collecting every
    failure rather than stopping at the first names all the gaps at once.
    """

    async def _week(payload):
        await avery_calendar(action="week", any_day=payload)

    async def _month(payload):
        await avery_calendar(action="month", month=payload)

    async def _preview_any_day(payload):
        await avery_routines(action="preview", routine_ref="active", any_day=payload)

    async def _preview_routine_ref(payload):
        await avery_routines(action="preview", routine_ref=payload, any_day="2026-08-17")

    async def _materialize(payload):
        await avery_routines(action="materialize", any_day=payload)

    entry_points = {
        "avery_calendar week (any_day)": _week,
        "avery_calendar month (month)": _month,
        "avery_routines preview (any_day)": _preview_any_day,
        "avery_routines preview (routine_ref)": _preview_routine_ref,
        "avery_routines materialize (any_day)": _materialize,
    }

    failures = []
    for payload in _TRAVERSAL_PAYLOADS:
        for label, call in entry_points.items():
            calls = _install(lambda r: httpx.Response(200, json={}))
            try:
                await call(payload)
            except ValueError:
                pass
            else:
                failures.append(f"{label} did not raise for payload {payload!r}")
            if calls:
                failures.append(
                    f"{label} issued {len(calls)} HTTP call(s) for payload "
                    f"{payload!r} before raising: {calls}"
                )
    assert failures == []


async def test_trailing_newline_is_rejected_before_any_request_is_sent():
    """Pins the regex-anchoring fix: _require_month_key and
    _require_routine_ref used to anchor with a bare `$`, which matches
    immediately before a single trailing newline rather than only at the
    true end of the string -- so "2026-08\n" passed _require_month_key and
    "123\n" passed _require_routine_ref. Not exploitable today (httpx
    rejects embedded non-printable characters before issuing the request),
    but a validator whose contract is "accepts only exactly this shape"
    should hold on its own terms rather than lean on a downstream layer's
    incidental rejection. For each affected entry point, the trailing-
    newline payload must both raise ValueError AND cause zero HTTP calls.
    """

    async def _month(payload):
        await avery_calendar(action="month", month=payload)

    async def _preview_routine_ref(payload):
        await avery_routines(action="preview", routine_ref=payload, any_day="2026-08-17")

    entry_points = {
        "avery_calendar month (month)": ("2026-08\n", _month),
        "avery_routines preview (routine_ref)": ("123\n", _preview_routine_ref),
    }

    failures = []
    for label, (payload, call) in entry_points.items():
        calls = _install(lambda r: httpx.Response(200, json={}))
        try:
            await call(payload)
        except ValueError:
            pass
        else:
            failures.append(f"{label} did not raise for payload {payload!r}")
        if calls:
            failures.append(
                f"{label} issued {len(calls)} HTTP call(s) for payload "
                f"{payload!r} before raising: {calls}"
            )
    assert failures == []
