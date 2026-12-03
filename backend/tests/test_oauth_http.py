"""The OAuth surface over HTTP: discovery, /oauth/*, and the cookie-only
consent and connected-apps API the Avery UI uses."""

from datetime import datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from starlette.applications import Starlette
from starlette.routing import Mount

from app.config import settings
from app.models import OAuthClient
from tests.oauth_helpers import (  # noqa: F401  -- remote_mcp is a fixture
    BASE,
    CLAUDE_CALLBACK,
    CLAUDE_CIMD_URL,
    RESOURCE,
    connect,
    query_of,
    refresh,
    remote_mcp,
    signed_in,
)

# ------------------------------------------------------------------ discovery


async def test_metadata_documents_are_exact(remote_mcp):
    http = remote_mcp.make()
    r = await http.get("/.well-known/oauth-authorization-server")
    assert r.status_code == 200
    meta = r.json()
    assert meta["issuer"] == BASE
    assert meta["authorization_endpoint"] == f"{BASE}/oauth/authorize"
    assert meta["token_endpoint"] == f"{BASE}/oauth/token"
    assert meta["registration_endpoint"] == f"{BASE}/oauth/register"
    assert meta["revocation_endpoint"] == f"{BASE}/oauth/revoke"
    assert meta["client_id_metadata_document_supported"] is True
    assert "none" in meta["token_endpoint_auth_methods_supported"]
    assert meta["code_challenge_methods_supported"] == ["S256"]
    assert meta["scopes_supported"] == ["avery"]
    assert meta["grant_types_supported"] == ["authorization_code", "refresh_token"]
    assert meta["response_types_supported"] == ["code"]
    assert "offline_access" not in r.text

    for path in ("/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource"):
        prm = (await http.get(path)).json()
        assert prm["resource"] == RESOURCE
        assert prm["authorization_servers"] == [BASE]
        assert prm["scopes_supported"] == ["avery"]
        assert prm["bearer_methods_supported"] == ["header"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/.well-known/oauth-authorization-server"),
        ("GET", "/.well-known/oauth-protected-resource"),
        ("GET", "/.well-known/oauth-protected-resource/mcp"),
        ("GET", "/oauth/authorize"),
        ("POST", "/oauth/token"),
        ("POST", "/oauth/register"),
        ("POST", "/oauth/revoke"),
    ],
)
async def test_everything_is_404_when_disabled(remote_mcp, monkeypatch, method, path):
    monkeypatch.setattr(settings, "public_base_url", "")
    r = await remote_mcp.make().request(method, path)
    assert r.status_code == 404


async def test_spa_fallback_skips_mcp_paths(tmp_path):
    from app.main import _SPAStaticFiles

    (tmp_path / "index.html").write_text("<html>spa</html>")
    spa = Starlette(routes=[Mount("/", _SPAStaticFiles(directory=tmp_path, html=True))])
    async with AsyncClient(transport=ASGITransport(app=spa), base_url="http://t") as http:
        for path in ("/mcp", "/oauth/token", "/oauth", "/.well-known/oauth-authorization-server", "/api/x"):
            assert (await http.get(path)).status_code == 404, path
        r = await http.get("/tasks")
        assert r.status_code == 200 and "spa" in r.text


# ----------------------------------------------------------------- the flow


@pytest.mark.parametrize("kind", ["cimd", "dcr_loopback"])
async def test_full_flow_then_refresh(remote_mcp, kind):
    browser = await signed_in(remote_mcp)
    if kind == "cimd":
        tokens = await connect(remote_mcp, browser)
    else:
        tokens = await connect(remote_mcp, browser, cimd=False,
                               registered_uri="http://127.0.0.1/callback",
                               redirect_uri="http://127.0.0.1:5555/callback")
    assert tokens["token_type"] == "Bearer"
    assert tokens["expires_in"] == 3600
    assert tokens["scope"] == "avery"

    data = await remote_mcp.make().get("/api/tasks", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert data.status_code == 200

    r = await refresh(remote_mcp, tokens)
    assert r.status_code == 200, r.text
    assert r.json()["refresh_token"] != tokens["refresh_token"]


@pytest.mark.parametrize("auth_method", ["client_secret_post", "client_secret_basic"])
async def test_dcr_client_with_a_secret_based_method_exchanges_and_refreshes(remote_mcp, auth_method):
    """Design: a DCR client gets the secret it asked for, which is never stored
    or checked; PKCE and the exact redirect URI protect the flow. Clients that
    register this way (and present their secret at /oauth/token) must work."""
    browser = await signed_in(remote_mcp)
    tokens = await connect(remote_mcp, browser, cimd=False, auth_method=auth_method,
                           redirect_uri="https://app.example/cb")
    r = await refresh(remote_mcp, tokens)
    assert r.status_code == 200, r.text


async def test_refresh_succeeds_when_cimd_refetch_fails(remote_mcp):
    tokens = await connect(remote_mcp, await signed_in(remote_mcp))
    async with remote_mcp.session_factory() as s:
        await s.execute(update(OAuthClient).values(fetched_at=datetime.now() - timedelta(hours=25)))
        await s.commit()
    remote_mcp.fetch.fail = True
    r = await refresh(remote_mcp, tokens)
    assert r.status_code == 200, r.text


async def test_concurrent_refreshes_agree_on_the_next_refresh_token(remote_mcp):
    import asyncio

    tokens = await connect(remote_mcp, await signed_in(remote_mcp))
    first, second = await asyncio.gather(refresh(remote_mcp, tokens), refresh(remote_mcp, tokens))
    assert first.status_code == 200 and second.status_code == 200, (first.text, second.text)
    assert first.json()["refresh_token"] == second.json()["refresh_token"]
    following = await refresh(remote_mcp, {**tokens, "refresh_token": first.json()["refresh_token"]})
    assert following.status_code == 200, following.text


async def test_token_endpoint_never_refetches_client_metadata(remote_mcp):
    tokens = await connect(remote_mcp, await signed_in(remote_mcp))
    async with remote_mcp.session_factory() as s:
        await s.execute(update(OAuthClient).values(fetched_at=datetime.now() - timedelta(days=30)))
        await s.commit()
    calls = remote_mcp.fetch.calls
    assert (await refresh(remote_mcp, tokens)).status_code == 200
    assert remote_mcp.fetch.calls == calls


async def test_token_refuses_bad_pkce_and_changed_redirect(remote_mcp):
    browser = await signed_in(remote_mcp)
    api = remote_mcp.make()
    from tests.oauth_helpers import pkce_pair

    for tamper in ("verifier", "redirect"):
        verifier, challenge = pkce_pair()
        r = await api.get("/oauth/authorize", params={
            "response_type": "code", "client_id": CLAUDE_CIMD_URL, "redirect_uri": CLAUDE_CALLBACK,
            "code_challenge": challenge, "code_challenge_method": "S256", "state": "s",
            "resource": RESOURCE,
        })
        request_id = query_of(r.headers["location"])["request"]
        approved = await browser.post(f"/api/oauth/requests/{request_id}/approve")
        code = query_of(approved.json()["redirect_url"])["code"]
        r = await api.post("/oauth/token", data={
            "grant_type": "authorization_code", "code": code, "client_id": CLAUDE_CIMD_URL,
            "redirect_uri": CLAUDE_CALLBACK if tamper == "verifier" else "https://claude.ai/elsewhere",
            "code_verifier": "wrong-" + verifier if tamper == "verifier" else verifier,
        })
        assert r.status_code == 400, tamper
        assert r.json()["error"] in {"invalid_grant", "invalid_request"}


async def test_authorize_with_a_foreign_resource_redirects_with_an_error(remote_mcp):
    from tests.oauth_helpers import pkce_pair

    _, challenge = pkce_pair()
    r = await remote_mcp.make().get("/oauth/authorize", params={
        "response_type": "code", "client_id": CLAUDE_CIMD_URL, "redirect_uri": CLAUDE_CALLBACK,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": "s",
        "resource": "https://evil.example/mcp",
    })
    assert r.status_code == 302
    assert query_of(r.headers["location"])["error"] == "invalid_request"


async def test_dcr_with_a_web_redirect_on_http_is_refused(remote_mcp):
    r = await remote_mcp.make().post("/oauth/register", json={
        "client_name": "Sketchy", "redirect_uris": ["http://evil.example/cb"],
        "token_endpoint_auth_method": "none",
    })
    assert r.status_code == 400
    assert r.json()["error"] == "invalid_redirect_uri"


# ------------------------------------------------------------- consent API

HUMAN_ONLY = [
    ("GET", "/api/oauth/requests/x"),
    ("POST", "/api/oauth/requests/x/approve"),
    ("POST", "/api/oauth/requests/x/deny"),
    ("GET", "/api/oauth/grants"),
    ("DELETE", "/api/oauth/grants/1"),
    ("GET", "/api/oauth/info"),
    ("POST", "/api/agent-tokens"),
    ("PATCH", "/api/auth/me"),
]


@pytest.mark.parametrize(("method", "path"), HUMAN_ONLY)
async def test_consent_api_refuses_bearer_and_anonymous(remote_mcp, method, path):
    tokens = await connect(remote_mcp, await signed_in(remote_mcp))
    caller = remote_mcp.make()
    r = await caller.request(method, path, headers={"Authorization": f"Bearer {tokens['access_token']}"},
                             json={} if method in {"POST", "PATCH"} else None)
    assert r.status_code == 403, r.text
    r = await remote_mcp.make().request(method, path, json={} if method in {"POST", "PATCH"} else None)
    assert r.status_code == 401


async def test_consent_request_describes_the_client(remote_mcp):
    from tests.oauth_helpers import pkce_pair

    browser = await signed_in(remote_mcp)
    _, challenge = pkce_pair()
    r = await remote_mcp.make().get("/oauth/authorize", params={
        "response_type": "code", "client_id": CLAUDE_CIMD_URL, "redirect_uri": CLAUDE_CALLBACK,
        "code_challenge": challenge, "code_challenge_method": "S256",
    })
    request_id = query_of(r.headers["location"])["request"]
    info = (await browser.get(f"/api/oauth/requests/{request_id}")).json()
    assert info["client_name"] == "Claude"
    assert info["identity"] == "published"
    assert info["publisher_host"] == "claude.ai"
    assert info["redirect_host"] == "claude.ai"
    assert info["expires_at"]

    denied = await browser.post(f"/api/oauth/requests/{request_id}/deny")
    assert query_of(denied.json()["redirect_url"])["error"] == "access_denied"
    assert (await browser.get(f"/api/oauth/requests/{request_id}")).status_code == 404


async def test_unknown_request_is_404(remote_mcp):
    browser = await signed_in(remote_mcp)
    for method, path in [("GET", "/api/oauth/requests/nope"), ("POST", "/api/oauth/requests/nope/approve"),
                         ("POST", "/api/oauth/requests/nope/deny")]:
        assert (await browser.request(method, path)).status_code == 404


async def test_revoke_endpoint_is_200_and_revokes(remote_mcp):
    tokens = await connect(remote_mcp, await signed_in(remote_mcp))
    api = remote_mcp.make()
    assert (await api.post("/oauth/revoke", data={"token": "unknown"})).status_code == 200
    r = await api.post("/oauth/revoke", data={"token": tokens["refresh_token"], "client_id": tokens["client_id"]})
    assert r.status_code == 200
    data = await api.get("/api/tasks", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert data.status_code == 401
    assert (await refresh(remote_mcp, tokens)).status_code == 400


async def test_grants_list_and_disconnect(remote_mcp):
    owner = await signed_in(remote_mcp)
    tokens = await connect(remote_mcp, owner)
    grants = (await owner.get("/api/oauth/grants")).json()
    assert len(grants) == 1
    assert grants[0]["client_name"] == "Claude"
    assert grants[0]["identity"] == "published"
    assert grants[0]["redirect_host"] == "claude.ai"

    stranger = await signed_in(remote_mcp, "stranger@example.com")
    assert (await stranger.delete(f"/api/oauth/grants/{grants[0]['id']}")).status_code == 404
    assert (await stranger.get("/api/oauth/grants")).json() == []

    assert (await owner.delete(f"/api/oauth/grants/{grants[0]['id']}")).status_code == 204
    assert (await owner.get("/api/oauth/grants")).json() == []
    r = await refresh(remote_mcp, tokens)
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


async def test_agent_token_list_excludes_oauth_tokens(remote_mcp):
    owner = await signed_in(remote_mcp)
    await connect(remote_mcp, owner)
    made = await owner.post("/api/agent-tokens", json={"name": "my bot"})
    assert made.status_code == 201
    assert [t["name"] for t in (await owner.get("/api/agent-tokens")).json()] == ["my bot"]


async def test_info_reports_the_mcp_url(remote_mcp, monkeypatch):
    owner = await signed_in(remote_mcp)
    assert (await owner.get("/api/oauth/info")).json() == {"mcp_url": RESOURCE}
    monkeypatch.setattr(settings, "public_base_url", "")
    assert (await owner.get("/api/oauth/info")).json() == {"mcp_url": None}
