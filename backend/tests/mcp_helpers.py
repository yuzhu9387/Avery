"""Shared MCP test harness.

Every `avery_*` tool test module needs the same two things: an autouse
fixture that resets `mcp_server.shared._client` around each test (so no test
can leak its mock transport into the next one), and a mock-transport recorder
that installs a fresh `AveryClient` and hands back the list of
`(method, path, params, json)` calls it received, in order.

Task 2 (avery_events) is the first tool built past avery_today, and six more
entity tools follow it -- rather than have each of their test files paste in
a verbatim copy of this logic, it lives here once. Import `_install` and use
the `reset_mcp_client` fixture (already wired in as autouse via
tests/conftest.py) from every `test_mcp_tools_*.py` module.

`params` is a plain dict of the request's query string (`dict(request.url.
params)`), captured alongside the body rather than folded into the path or
dropped: every entity tool has a `list` action that sends its window as query
params (`start`/`end` here; similar filters on later entities), so a harness
that only recorded the path would let a test assert "hits the right route"
while never checking that the params it named were actually sent -- exactly
the gap Task 2's review caught in `test_list_passes_the_window_as_params`.
"""

from __future__ import annotations

import json as _json

import httpx

import mcp_server.shared as shared_mod
from mcp_server.client import AveryClient


def _install(handler) -> list:
    """Point mcp_server.shared at a mock transport and return the list of
    (method, path, params, json) tuples it records, in call order."""
    calls: list[tuple[str, str, dict, object]] = []

    def _recording_handler(request: httpx.Request):
        body = None
        if request.content:
            body = _json.loads(request.content)
        params = dict(request.url.params)
        calls.append((request.method, request.url.path, params, body))
        return handler(request)

    transport = httpx.MockTransport(_recording_handler)
    shared_mod._client = AveryClient(
        base_url="http://test", token="test-token", transport=transport
    )
    return calls
