"""Shared pieces for the OAuth / remote-MCP tests: a stand-in for fetching
client metadata documents, PKCE, and well-known values."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets

import httpx

from app.services.oauth_clients import ClientMetadataError, fetch_client_metadata

CLAUDE_CIMD_URL = "https://claude.ai/oauth/test-client-metadata"
CLAUDE_CALLBACK = "https://claude.ai/api/mcp/auth_callback"
PUBLIC_IP = "160.79.104.10"


def claude_doc(**overrides) -> dict:
    doc = {
        "client_id": CLAUDE_CIMD_URL,
        "client_name": "Claude",
        "redirect_uris": [CLAUDE_CALLBACK],
        "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"],
    }
    doc.update(overrides)
    return doc


class FakeCimd:
    """A `fetch` for ClientStore that serves `docs` through the real
    fetch_client_metadata (so every validation rule applies), over a mock
    transport and a resolver that answers with a public address. Counts
    fetches; `fail = True` makes every fetch raise as an unreachable host
    would."""

    def __init__(self, docs: dict[str, dict]):
        self.docs = docs
        self.calls = 0
        self.fail = False

    async def __call__(self, url: str):
        self.calls += 1
        if self.fail:
            raise ClientMetadataError("unreachable")

        def handler(request: httpx.Request) -> httpx.Response:
            doc = self.docs.get(str(request.url))
            if doc is None:
                return httpx.Response(404)
            return httpx.Response(200, content=json.dumps(doc).encode(),
                                  headers={"content-type": "application/json"})

        async def resolve(host: str) -> list[str]:
            return [PUBLIC_IP]

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return await fetch_client_metadata(url, http=http, resolve=resolve, allowed_hosts=[])


def fake_cimd(docs: dict[str, dict] | None = None) -> FakeCimd:
    return FakeCimd(docs if docs is not None else {CLAUDE_CIMD_URL: claude_doc()})


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


# ----------------------------------------------------------- HTTP test harness

from collections.abc import Callable  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from urllib.parse import parse_qs, quote, urlsplit  # noqa: E402

import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

BASE = "https://avery.test"
RESOURCE = f"{BASE}/mcp"


@dataclass
class RemoteEnv:
    make: Callable[[], AsyncClient]
    fetch: FakeCimd
    session_factory: async_sessionmaker


@pytest_asyncio.fixture
async def remote_mcp(tmp_path, monkeypatch):
    """The app with the remote MCP server switched on, on its own SQLite file
    with a fresh session per request (nested in-process tool calls and
    concurrent requests cannot share one session), and a fake CIMD fetch."""
    from app import mcp_http
    from app.config import settings
    from app.database import Base, enable_sqlite_foreign_keys, get_session
    from app.main import app as fastapi_app

    monkeypatch.setattr(settings, "public_base_url", BASE)
    monkeypatch.setattr(settings, "oauth_redirect_base", BASE)
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'remote.db'}")
    enable_sqlite_foreign_keys(engine)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override():
        async with factory() as s:
            yield s

    fastapi_app.dependency_overrides[get_session] = _override
    fetch = fake_cimd()
    mcp_http.configure(session_factory=factory, fetch=fetch)
    # As in the server process (mcp_http.install); conftest unsets it per test.
    from mcp_server import shared
    monkeypatch.setattr(shared, "_remote_factory", mcp_http._remote_client_factory(fastapi_app))
    created: list[AsyncClient] = []

    def _make() -> AsyncClient:
        c = AsyncClient(transport=ASGITransport(app=fastapi_app), base_url=BASE)
        created.append(c)
        return c

    yield RemoteEnv(make=_make, fetch=fetch, session_factory=factory)
    for c in created:
        await c.aclose()
    fastapi_app.dependency_overrides.clear()
    mcp_http.configure()
    await engine.dispose()


async def signed_in(env: RemoteEnv, email: str = "owner@example.com") -> AsyncClient:
    browser = env.make()
    r = await browser.post("/api/auth/signup", json={"email": email, "password": "password123", "name": "Owner"})
    assert r.status_code == 201, r.text
    return browser


def query_of(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


async def connect(
    env: RemoteEnv,
    browser: AsyncClient,
    *,
    cimd: bool = True,
    redirect_uri: str = CLAUDE_CALLBACK,
    registered_uri: str | None = None,
    client_name: str = "Test App",
    auth_method: str = "none",
) -> dict:
    """Run the whole OAuth dance as an MCP client would, with `browser` (a
    signed-in cookie client) clicking Allow. Returns the token response plus
    `client_id` (and `client_secret` when a DCR client asked for a
    secret-based `auth_method`, which it then presents at /oauth/token the
    way that method says)."""
    api = env.make()
    verifier, challenge = pkce_pair()
    client_secret = None
    if cimd:
        client_id = CLAUDE_CIMD_URL
    else:
        r = await api.post("/oauth/register", json={
            "client_name": client_name,
            "redirect_uris": [registered_uri or redirect_uri],
            "token_endpoint_auth_method": auth_method,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        })
        assert r.status_code == 201, r.text
        client_id = r.json()["client_id"]
        client_secret = r.json().get("client_secret")
        assert (client_secret is None) == (auth_method == "none"), r.text
    r = await api.get("/oauth/authorize", params={
        "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz",
        "scope": "avery", "resource": RESOURCE,
    })
    assert r.status_code == 302, r.text
    assert r.headers["location"].startswith(f"{BASE}/connect?request=")
    request_id = query_of(r.headers["location"])["request"]
    r = await browser.get(f"/api/oauth/requests/{request_id}")
    assert r.status_code == 200, r.text
    r = await browser.post(f"/api/oauth/requests/{request_id}/approve")
    assert r.status_code == 200, r.text
    code = query_of(r.json()["redirect_url"])["code"]
    creds = {"client_id": client_id, "client_secret": client_secret, "auth_method": auth_method}
    data, headers = _client_auth(creds)
    r = await api.post("/oauth/token", headers=headers, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
        "code_verifier": verifier, "resource": RESOURCE, **data,
    })
    assert r.status_code == 200, r.text
    return {**r.json(), **creds}


def _client_auth(creds: dict) -> tuple[dict, dict]:
    """Form fields and headers that authenticate the client at /oauth/token."""
    data = {"client_id": creds["client_id"]}
    headers = {}
    if creds.get("auth_method") == "client_secret_post":
        data["client_secret"] = creds["client_secret"]
    elif creds.get("auth_method") == "client_secret_basic":
        pair = f"{quote(creds['client_id'], safe='')}:{quote(creds['client_secret'], safe='')}"
        headers["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode()
    return data, headers


async def refresh(env: RemoteEnv, tokens: dict) -> AsyncClient:
    data, headers = _client_auth(tokens)
    return await env.make().post("/oauth/token", headers=headers, data={
        "grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], **data,
    })
