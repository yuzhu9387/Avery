"""/mcp over Streamable HTTP: who gets in, and that every call acts only as
the credential's own user — OAuth access tokens and hand-made agent tokens
alike, including when calls for different users run at the same time."""

import asyncio
from datetime import datetime, timedelta

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import update

from app import mcp_http
from app.config import settings
from app.models import AgentToken
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
import mcp_server.tools  # noqa: F401  -- registers every tool on shared.mcp
from mcp_server import shared
from mcp_server.client import AveryClient, AveryConfigError
from tests.mcp_helpers import _install
from tests.oauth_helpers import (  # noqa: F401  -- remote_mcp is a fixture
    BASE,
    connect,
    refresh,
    remote_mcp,
    signed_in,
)


@pytest_asyncio.fixture
async def mcp_env(remote_mcp):
    """The session manager runs in a task of its own: its anyio task group
    must be entered and exited in the same task, and pytest-asyncio runs a
    fixture's setup and teardown in different ones."""
    started, stop = asyncio.Event(), asyncio.Event()

    async def run():
        async with mcp_http.running():
            started.set()
            await stop.wait()

    runner = asyncio.create_task(run())
    await started.wait()
    yield remote_mcp
    stop.set()
    await runner


async def mcp_rpc(http, token, method, params=None, *, headers=None):
    sent = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": "2025-11-25",
    }
    if token is not None:
        sent["Authorization"] = f"Bearer {token}"
    sent.update(headers or {})
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return await http.post("/mcp", json=body, headers=sent)


MODERN = "2026-07-28"


async def modern_rpc(http, token, method, params=None, *, headers=None):
    """A 2026-07-28 request: no initialize handshake; the protocol version
    rides in every request's _meta and in the MCP-Protocol-Version header."""
    params = dict(params or {})
    params["_meta"] = {
        "io.modelcontextprotocol/protocolVersion": MODERN,
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    sent = {"MCP-Protocol-Version": MODERN, "Mcp-Method": method}
    if method == "tools/call":
        sent["Mcp-Name"] = params["name"]
    sent.update(headers or {})
    return await mcp_rpc(http, token, method, params, headers=sent)


async def call_tool(env, token, name, arguments, *, rpc=mcp_rpc):
    r = await rpc(env.make(), token, "tools/call", {"name": name, "arguments": arguments})
    assert r.status_code == 200, r.text
    return r.json()["result"]


def tool_text(result) -> str:
    return "".join(c.get("text", "") for c in result["content"])


async def _agent_token(browser, name="bot") -> str:
    r = await browser.post("/api/agent-tokens", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["token"]


async def _task(browser, name) -> int:
    r = await browser.post("/api/tasks", json={"name": name, "tag_ids": []})
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ------------------------------------------------------------------ the door


async def test_mcp_401_has_resource_metadata(mcp_env):
    r = await mcp_rpc(mcp_env.make(), None, "tools/list")
    assert r.status_code == 401
    challenge = r.headers["www-authenticate"]
    assert challenge.startswith("Bearer")
    assert f'resource_metadata="{BASE}/.well-known/oauth-protected-resource/mcp"' in challenge


async def test_unknown_token_is_401(mcp_env):
    assert (await mcp_rpc(mcp_env.make(), "nope", "tools/list")).status_code == 401


@pytest.mark.parametrize("method", ["GET", "DELETE", "PUT"])
async def test_non_post_is_405(mcp_env, method):
    r = await mcp_env.make().request(method, "/mcp")
    assert r.status_code == 405


async def test_disabled_is_404(mcp_env, monkeypatch):
    monkeypatch.setattr(settings, "public_base_url", "")
    assert (await mcp_rpc(mcp_env.make(), None, "tools/list")).status_code == 404


async def test_wrong_host_is_421_before_auth(mcp_env):
    r = await mcp_rpc(mcp_env.make(), None, "tools/list", headers={"Host": "avery-xyz.a.run.app"})
    assert r.status_code == 421


@pytest.mark.parametrize("host", ["AVERY.TEST", "avery.test:443", "Avery.Test:443"])
async def test_host_check_ignores_case_and_the_default_port(mcp_env, host):
    r = await mcp_rpc(mcp_env.make(), None, "tools/list", headers={"Host": host})
    assert r.status_code == 401


async def test_allowed_hosts_setting_overrides(mcp_env, monkeypatch):
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "avery-xyz.a.run.app")
    r = await mcp_rpc(mcp_env.make(), None, "tools/list", headers={"Host": "avery-xyz.a.run.app"})
    assert r.status_code == 401


async def test_wrong_origin_is_403(mcp_env):
    r = await mcp_rpc(mcp_env.make(), None, "tools/list", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


async def test_own_origin_and_no_origin_pass(mcp_env):
    token = await _agent_token(await signed_in(mcp_env))
    for headers in ({"Origin": BASE}, {}):
        r = await mcp_rpc(mcp_env.make(), token, "tools/list", headers=headers)
        assert r.status_code == 200, (headers, r.text)


# --------------------------------------------------------------- the tools


@pytest.mark.parametrize("credential", ["cimd_oauth", "dcr_oauth", "agent_token"])
async def test_tools_list_matches_stdio(mcp_env, credential):
    browser = await signed_in(mcp_env)
    if credential == "cimd_oauth":
        token = (await connect(mcp_env, browser))["access_token"]
    elif credential == "dcr_oauth":
        token = (await connect(mcp_env, browser, cimd=False, redirect_uri="http://127.0.0.1:7777/cb",
                               registered_uri="http://127.0.0.1/cb"))["access_token"]
    else:
        token = await _agent_token(browser)

    r = await mcp_rpc(mcp_env.make(), token, "tools/list")
    assert r.status_code == 200, r.text
    remote = {t["name"] for t in r.json()["result"]["tools"]}
    local = {t.name for t in await shared.mcp.list_tools()}
    assert remote == local and len(local) >= 11


async def test_tool_call_returns_own_data(mcp_env):
    browser = await signed_in(mcp_env)
    await _task(browser, "Water the plants")
    token = (await connect(mcp_env, browser))["access_token"]
    result = await call_tool(mcp_env, token, "avery_tasks", {"action": "list"})
    assert result.get("isError") is not True
    assert "Water the plants" in tool_text(result)


async def test_cross_user_isolation_concurrent(mcp_env):
    alice = await signed_in(mcp_env, "alice@example.com")
    bob = await signed_in(mcp_env, "bob@example.com")
    await _task(alice, "ALICE-ONLY")
    bob_task = await _task(bob, "BOB-ONLY")
    creds = {
        "alice": [(await connect(mcp_env, alice))["access_token"], await _agent_token(alice)],
        "bob": [(await connect(mcp_env, bob, cimd=False, client_name="Bob's app",
                               redirect_uri="https://bob.example/cb"))["access_token"],
                await _agent_token(bob)],
    }
    calls = [(owner, token) for _ in range(2) for owner in ("alice", "bob") for token in creds[owner]]
    results = await asyncio.gather(
        *(call_tool(mcp_env, token, "avery_tasks", {"action": "list"}) for _, token in calls)
    )
    for (owner, _), result in zip(calls, results, strict=True):
        text = tool_text(result)
        mine, theirs = ("ALICE-ONLY", "BOB-ONLY") if owner == "alice" else ("BOB-ONLY", "ALICE-ONLY")
        assert mine in text and theirs not in text, (owner, text)

    stolen = await call_tool(mcp_env, creds["alice"][0], "avery_tasks", {"action": "get", "task_id": bob_task})
    assert stolen["isError"] is True
    assert "BOB-ONLY" not in tool_text(stolen)
    assert "not found" in tool_text(stolen).lower()


# ------------------------------------------- the 2026-07-28 protocol era
# Claude's first request on a connection uses this era; clients on 2025-11-25
# and earlier keep using the initialize handshake (every test above).


async def test_modern_discover(mcp_env):
    token = await _agent_token(await signed_in(mcp_env))
    r = await modern_rpc(mcp_env.make(), token, "server/discover")
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    assert MODERN in result["supportedVersions"]
    assert "tools" in result["capabilities"]
    assert "Avery is the user's personal calendar" in result["instructions"]


async def test_modern_tools_list_matches_stdio(mcp_env):
    token = (await connect(mcp_env, await signed_in(mcp_env)))["access_token"]
    r = await modern_rpc(mcp_env.make(), token, "tools/list")
    assert r.status_code == 200, r.text
    remote = {t["name"] for t in r.json()["result"]["tools"]}
    local = {t.name for t in await shared.mcp.list_tools()}
    assert remote == local and len(local) >= 11


async def test_modern_tool_call_returns_own_data(mcp_env):
    browser = await signed_in(mcp_env)
    await _task(browser, "Water the plants")
    token = (await connect(mcp_env, browser))["access_token"]
    result = await call_tool(mcp_env, token, "avery_tasks", {"action": "list"}, rpc=modern_rpc)
    assert result.get("isError") is not True
    assert "Water the plants" in tool_text(result)


async def test_modern_offers_no_subscriptions(mcp_env):
    """Avery publishes no change notifications, so it must not advertise them
    or hold a subscriptions/listen stream open (an idle stream keeps a
    pay-per-request instance busy)."""
    token = await _agent_token(await signed_in(mcp_env))
    caps = (await modern_rpc(mcp_env.make(), token, "server/discover")).json()["result"]["capabilities"]
    assert not caps["tools"].get("listChanged")
    assert "resources" not in caps or not caps["resources"].get("subscribe")
    r = await modern_rpc(mcp_env.make(), token, "subscriptions/listen", {"notifications": {"toolsListChanged": True}})
    assert r.headers["content-type"].startswith("application/json"), r.headers
    assert r.json()["error"]["code"] == -32601, r.text


@pytest.mark.parametrize("token", [None, "nope"])
async def test_modern_bad_token_is_401_with_resource_metadata(mcp_env, token):
    r = await modern_rpc(mcp_env.make(), token, "tools/list")
    assert r.status_code == 401
    assert f'resource_metadata="{BASE}/.well-known/oauth-protected-resource/mcp"' in r.headers["www-authenticate"]


async def test_modern_wrong_host_is_421_before_auth(mcp_env):
    r = await modern_rpc(mcp_env.make(), None, "tools/list", headers={"Host": "avery-xyz.a.run.app"})
    assert r.status_code == 421


async def test_cross_user_isolation_both_eras_concurrent(mcp_env):
    alice = await signed_in(mcp_env, "alice@example.com")
    bob = await signed_in(mcp_env, "bob@example.com")
    await _task(alice, "ALICE-ONLY")
    await _task(bob, "BOB-ONLY")
    tokens = {
        "alice": (await connect(mcp_env, alice))["access_token"],
        "bob": (await connect(mcp_env, bob, cimd=False, client_name="Bob's app",
                              redirect_uri="https://bob.example/cb"))["access_token"],
    }
    calls = [(owner, rpc) for _ in range(3) for owner in ("alice", "bob") for rpc in (mcp_rpc, modern_rpc)]
    results = await asyncio.gather(
        *(call_tool(mcp_env, tokens[owner], "avery_tasks", {"action": "list"}, rpc=rpc) for owner, rpc in calls)
    )
    for (owner, rpc), result in zip(calls, results, strict=True):
        text = tool_text(result)
        mine, theirs = ("ALICE-ONLY", "BOB-ONLY") if owner == "alice" else ("BOB-ONLY", "ALICE-ONLY")
        assert mine in text and theirs not in text, (owner, rpc.__name__, text)


async def test_expired_access_token_is_401_then_refresh_works(mcp_env):
    browser = await signed_in(mcp_env)
    tokens = await connect(mcp_env, browser)
    async with mcp_env.session_factory() as s:
        await s.execute(update(AgentToken).where(AgentToken.oauth_grant_id.is_not(None))
                        .values(expires_at=datetime.now() - timedelta(seconds=1)))
        await s.commit()
    assert (await mcp_rpc(mcp_env.make(), tokens["access_token"], "tools/list")).status_code == 401
    renewed = await refresh(mcp_env, {**tokens})
    assert renewed.status_code == 200, renewed.text
    r = await mcp_rpc(mcp_env.make(), renewed.json()["access_token"], "tools/list")
    assert r.status_code == 200


async def test_disconnected_grant_is_401(mcp_env):
    browser = await signed_in(mcp_env)
    tokens = await connect(mcp_env, browser)
    (grant,) = (await browser.get("/api/oauth/grants")).json()
    assert (await browser.delete(f"/api/oauth/grants/{grant['id']}")).status_code == 204
    assert (await mcp_rpc(mcp_env.make(), tokens["access_token"], "tools/list")).status_code == 401


async def test_revoked_agent_token_is_401(mcp_env):
    browser = await signed_in(mcp_env)
    token = await _agent_token(browser)
    (row,) = (await browser.get("/api/agent-tokens")).json()
    assert (await browser.delete(f"/api/agent-tokens/{row['id']}")).status_code == 204
    assert (await mcp_rpc(mcp_env.make(), token, "tools/list")).status_code == 401


async def test_other_workspace_agent_token_is_401(mcp_env):
    browser = await signed_in(mcp_env)
    token = await _agent_token(browser)
    async with mcp_env.session_factory() as s:
        await s.execute(update(AgentToken).values(workspace="work"))
        await s.commit()
    assert (await mcp_rpc(mcp_env.make(), token, "tools/list")).status_code == 401


# ------------------------------------------------------ the client underneath


async def test_remote_auth_error_message_mentions_reconnecting():
    transport = httpx.MockTransport(lambda r: httpx.Response(401, json={"detail": "not authenticated"}))
    remote = AveryClient(base_url="http://avery.internal", token="t", transport=transport, remote=True)
    with pytest.raises(Exception) as caught:
        await remote.get("/api/tasks")
    assert "Reconnect Avery" in str(caught.value)
    assert "AVERY_AGENT_TOKEN" not in str(caught.value)

    local = AveryClient(base_url="http://x", token="t", transport=transport)
    with pytest.raises(Exception) as caught:
        await local.get("/api/tasks")
    assert "AVERY_AGENT_TOKEN" in str(caught.value)


async def test_remote_not_found_has_no_local_hint():
    transport = httpx.MockTransport(lambda r: httpx.Response(404, json={"detail": "task 9 not found"}))
    remote = AveryClient(base_url="http://avery.internal", token="t", transport=transport, remote=True)
    with pytest.raises(Exception) as caught:
        await remote.get("/api/tasks/9")
    assert str(caught.value) == "task 9 not found"


async def test_server_process_without_token_fails_closed(monkeypatch):
    """Serving /mcp, a tool call that somehow lost its caller's access token
    must not fall back to the stdio client (AVERY_AGENT_TOKEN's owner)."""
    _install(lambda r: httpx.Response(200, json=[]))  # a working stdio client exists
    monkeypatch.setattr(shared, "_remote_factory", lambda token: pytest.fail("no token to build from"))
    with pytest.raises(AveryConfigError):
        shared._get_client()


async def test_stdio_path_unchanged():
    calls = _install(lambda r: httpx.Response(200, json=[]))
    assert shared._get_client() is shared._client
    await shared._get_client().get("/api/tasks")
    assert calls[0][1] == "/api/tasks"


# ------------------------------------------------- errors the model gets to read


async def _tool_error_text(name, arguments) -> str:
    """What a client reads back when the tool fails, through the SDK's own
    call_tool handling (both transports go through it)."""
    with pytest.raises(ToolError) as caught:
        await shared.mcp.call_tool(name, arguments)
    assert not isinstance(caught.value, UnexpectedToolError), caught.value
    return str(caught.value)


async def test_argument_check_message_reaches_the_model():
    _install(lambda r: pytest.fail("rejected before any request"))
    text = await _tool_error_text("avery_events", {
        "action": "create", "title": "Dentist",
        "start_at": "2026-12-03T10:00:00Z", "end_at": "2026-12-03T11:00:00",
    })
    assert "carries a timezone offset" in text


async def test_avery_api_error_message_reaches_the_model():
    _install(lambda r: httpx.Response(401, json={"detail": "not authenticated"}))
    text = await _tool_error_text("avery_tasks", {"action": "list"})
    assert "AVERY_AGENT_TOKEN" in text  # the stdio hint for a rejected token


async def test_a_crash_stays_on_the_server():
    def crash(request):
        raise KeyError("internal detail")
    _install(crash)
    with pytest.raises(UnexpectedToolError) as caught:
        await shared.mcp.call_tool("avery_tasks", {"action": "list"})
    assert "internal detail" not in str(caught.value)

