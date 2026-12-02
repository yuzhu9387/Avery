"""Which OAuth clients Avery will talk to, and how it learns who they are.

Any spec-compliant MCP client may connect (the user decides on the consent
page), but every redirect URI must pass one policy, and fetching a client's
metadata document must never reach an internal address.
"""

import json
from datetime import datetime, timedelta

import httpx
import pytest
from mcp.server.auth.provider import RegistrationError
from mcp.shared.auth import InvalidRedirectUriError, OAuthClientInformationFull
from pydantic import AnyUrl

from app.models import OAuthClient, OAuthGrant, User
from app.services.oauth_clients import (
    AveryClientInfo,
    ClientMetadataError,
    ClientStore,
    fetch_client_metadata,
    redirect_uri_allowed,
    redirect_uri_matches,
)
from tests.oauth_helpers import CLAUDE_CALLBACK, CLAUDE_CIMD_URL, PUBLIC_IP, claude_doc, fake_cimd

# ------------------------------------------------------------ redirect policy


@pytest.mark.parametrize(
    "uri",
    [
        "https://claude.ai/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
        "http://localhost:33418/cb",
        "http://127.0.0.1/callback",
        "http://[::1]:9/cb",
        "cursor://anysphere.cursor-retrieval/oauth/callback",
        "com.example.app:/cb",
    ],
)
def test_redirect_policy_allows(uri):
    assert redirect_uri_allowed(uri) is True


@pytest.mark.parametrize(
    "uri",
    [
        "http://example.com/cb",
        "http://localhost.evil.com/cb",
        "javascript:alert(1)",
        "data:text/html,x",
        "file:///etc/passwd",
        "about:blank",
        "vbscript:x",
        "blob:https://a.com/x",
        "https://claude.ai/cb#frag",
        "https:///no-host",
        "not a uri",
        "ftp://evil.com/x",
        "ws://evil.com/x",
        "wss://evil.com/x",
        "mailto:attacker@evil.com",
        "tel:+15555550100",
        "sms:+15555550100",
        "view-source:https://evil.com",
        "filesystem:https://evil.com/x",
        "chrome://settings",
        "chrome-extension://abc/cb",
        "intent://x#Intent;end",
        "ms-msdt:/id",
    ],
)
def test_redirect_policy_refuses(uri):
    assert redirect_uri_allowed(uri) is False


def test_loopback_port_is_ignored_but_https_port_is_not():
    assert redirect_uri_matches("http://localhost/callback", "http://localhost:51234/callback")
    assert redirect_uri_matches("http://127.0.0.1:1/callback", "http://127.0.0.1:2/callback")
    assert not redirect_uri_matches("http://localhost/callback", "http://localhost:5/other")
    assert not redirect_uri_matches("http://localhost/callback", "http://127.0.0.1:5/callback")
    assert not redirect_uri_matches("https://a.com/cb", "https://a.com:8443/cb")
    assert redirect_uri_matches(CLAUDE_CALLBACK, CLAUDE_CALLBACK)


def test_client_validates_loopback_with_any_port_and_returns_the_requested_uri():
    client = AveryClientInfo(
        client_id="c", client_name="Code", redirect_uris=["http://localhost/callback"],
        token_endpoint_auth_method="none", scope="avery",
    )
    chosen = client.validate_redirect_uri(AnyUrl("http://localhost:51234/callback"))
    assert str(chosen) == "http://localhost:51234/callback"
    with pytest.raises(InvalidRedirectUriError):
        client.validate_redirect_uri(AnyUrl("http://localhost:51234/elsewhere"))


# ------------------------------------------------------------------ CIMD fetch


def _serving(body, *, status=200, content_type="application/json", seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        payload = body if isinstance(body, bytes) else json.dumps(body).encode()
        return httpx.Response(status, content=payload, headers={"content-type": content_type})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _resolving(*ips):
    async def resolve(host):
        return list(ips)

    return resolve


@pytest.mark.parametrize(
    ("url", "ips", "allowed"),
    [
        ("http://claude.ai/oauth/x", [PUBLIC_IP], []),
        ("https://claude.ai:8443/oauth/x", [PUBLIC_IP], []),
        ("https://claude.ai", [PUBLIC_IP], []),
        ("https://claude.ai/", [PUBLIC_IP], []),
        ("https://u@claude.ai/oauth/x", [PUBLIC_IP], []),
        ("https://claude.ai/oauth/x?q=1", [PUBLIC_IP], []),
        ("https://claude.ai/oauth/x#f", [PUBLIC_IP], []),
        ("https://internal.example/x", ["10.0.0.5"], []),
        ("https://internal.example/x", ["127.0.0.1"], []),
        ("https://internal.example/x", ["169.254.169.254"], []),
        ("https://internal.example/x", ["100.64.0.1"], []),
        ("https://internal.example/x", ["::1"], []),
        ("https://internal.example/x", ["::ffff:10.0.0.1"], []),
        ("https://mixed.example/x", [PUBLIC_IP, "192.168.1.1"], []),
        ("https://10.0.0.5/x", [], []),
        ("https://chatgpt.com/oauth/x", [PUBLIC_IP], ["claude.ai"]),
    ],
)
async def test_cimd_refused_without_fetch(url, ips, allowed):
    seen = []
    async with _serving({"client_id": url}, seen=seen) as http:
        with pytest.raises(ClientMetadataError):
            await fetch_client_metadata(url, http=http, resolve=_resolving(*ips), allowed_hosts=allowed)
    assert seen == []


@pytest.mark.parametrize(
    ("body", "status", "content_type"),
    [
        (claude_doc(client_id="https://claude.ai/oauth/other"), 200, "application/json"),
        (claude_doc(redirect_uris=[]), 200, "application/json"),
        (claude_doc(redirect_uris=["javascript:alert(1)"]), 200, "application/json"),
        (claude_doc(token_endpoint_auth_method="client_secret_basic"), 200, "application/json"),
        ({k: v for k, v in claude_doc().items() if k != "client_name"}, 200, "application/json"),
        (b"<html>nope</html>", 200, "text/html"),
        (b"[1, 2]", 200, "application/json"),
        (claude_doc(), 404, "application/json"),
        (claude_doc(), 302, "application/json"),
        (json.dumps(claude_doc(client_name="x" * 70_000)).encode(), 200, "application/json"),
    ],
)
async def test_cimd_refused_after_fetch(body, status, content_type):
    async with _serving(body, status=status, content_type=content_type) as http:
        with pytest.raises(ClientMetadataError):
            await fetch_client_metadata(
                CLAUDE_CIMD_URL, http=http, resolve=_resolving(PUBLIC_IP), allowed_hosts=[]
            )


async def test_cimd_ok_builds_a_public_client():
    seen = []
    async with _serving(claude_doc(), seen=seen) as http:
        client = await fetch_client_metadata(
            CLAUDE_CIMD_URL, http=http, resolve=_resolving(PUBLIC_IP), allowed_hosts=["claude.ai"]
        )
    assert client.client_id == CLAUDE_CIMD_URL
    assert client.client_name == "Claude"
    assert client.scope == "avery"
    assert client.token_endpoint_auth_method == "none"
    assert client.client_secret is None
    assert set(client.grant_types) == {"authorization_code", "refresh_token"}
    assert [str(u) for u in client.redirect_uris] == [CLAUDE_CALLBACK]
    assert client.kind == "cimd"
    assert seen[0].headers["accept"] == "application/json"
    assert "metadata-flavor" not in seen[0].headers
    assert "authorization" not in seen[0].headers


# ---------------------------------------------------------------- client store


async def test_cimd_is_stored_and_reused_within_24h(session_factory):
    fetch = fake_cimd()
    store = ClientStore(session_factory, fetch=fetch)
    first = await store.get_client(CLAUDE_CIMD_URL)
    second = await store.get_client(CLAUDE_CIMD_URL)
    assert first is not None and second is not None
    assert second.client_name == "Claude"
    assert fetch.calls == 1


async def test_stale_cimd_copy_is_used_when_refetch_fails(session_factory):
    fetch = fake_cimd()
    now = datetime.now()
    store = ClientStore(session_factory, fetch=fetch, now=lambda: now)
    assert await store.get_client(CLAUDE_CIMD_URL) is not None

    later = ClientStore(session_factory, fetch=fetch, now=lambda: now + timedelta(hours=25))
    fetch.fail = True
    stale = await later.get_client(CLAUDE_CIMD_URL)
    assert stale is not None and stale.client_name == "Claude"
    assert fetch.calls == 2  # it did try


async def test_stale_cimd_copy_is_refreshed_when_refetch_works(session_factory):
    fetch = fake_cimd()
    now = datetime.now()
    await ClientStore(session_factory, fetch=fetch, now=lambda: now).get_client(CLAUDE_CIMD_URL)
    fetch.docs[CLAUDE_CIMD_URL] = claude_doc(client_name="Claude (renamed)")
    later = ClientStore(session_factory, fetch=fetch, now=lambda: now + timedelta(hours=25))
    assert (await later.get_client(CLAUDE_CIMD_URL)).client_name == "Claude (renamed)"


async def test_unknown_cimd_with_failing_fetch_is_none(session_factory):
    fetch = fake_cimd()
    fetch.fail = True
    assert await ClientStore(session_factory, fetch=fetch).get_client(CLAUDE_CIMD_URL) is None


async def test_metadata_host_restriction_applies_to_stored_clients_too(session_factory, monkeypatch):
    from app.config import settings

    store = ClientStore(session_factory, fetch=fake_cimd())
    assert await store.get_client(CLAUDE_CIMD_URL) is not None
    monkeypatch.setattr(settings, "mcp_client_metadata_hosts", "chatgpt.com")
    assert await store.get_client(CLAUDE_CIMD_URL) is None


def _dcr(**overrides) -> OAuthClientInformationFull:
    fields = dict(
        client_id="dcr-1", client_secret="s3cret", client_name="ChatGPT",
        redirect_uris=["https://chatgpt.com/connector_platform_oauth_redirect"],
        token_endpoint_auth_method="client_secret_post", scope="avery",
        grant_types=["authorization_code", "refresh_token"], response_types=["code"],
    )
    fields.update(overrides)
    return OAuthClientInformationFull(**fields)


async def test_dcr_register_stores_without_secret(session_factory, session):
    store = ClientStore(session_factory, fetch=fake_cimd())
    info = _dcr()
    await store.register(info)

    row = await session.get(OAuthClient, "dcr-1")
    assert row.kind == "dcr"
    assert "s3cret" not in row.client_info
    loaded = await store.get_client("dcr-1")
    assert loaded.client_secret is None
    # Nothing to check a secret against, so the token endpoint sees a public
    # client and ignores whatever secret the client presents (SDK 2 rejects a
    # secret-based method with no stored secret outright).
    assert loaded.token_endpoint_auth_method == "none"
    assert info.client_secret == "s3cret"  # what the client is told is untouched
    assert info.token_endpoint_auth_method == "client_secret_post"


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"redirect_uris": ["http://example.com/cb"]}, "invalid_redirect_uri"),
        ({"redirect_uris": ["https://ok.example/cb", "javascript:alert(1)"]}, "invalid_redirect_uri"),
        ({"client_name": None}, "invalid_client_metadata"),
        ({"client_name": "   "}, "invalid_client_metadata"),
    ],
)
async def test_dcr_refuses_bad_registrations(session_factory, overrides, error):
    store = ClientStore(session_factory, fetch=fake_cimd())
    with pytest.raises(RegistrationError) as caught:
        await store.register(_dcr(**overrides))
    assert caught.value.error == error
    assert await store.get_client("dcr-1") is None


async def test_dcr_missing_scope_becomes_avery(session_factory):
    store = ClientStore(session_factory, fetch=fake_cimd())
    await store.register(_dcr(scope=None))
    assert (await store.get_client("dcr-1")).scope == "avery"


async def test_dcr_accepts_loopback_and_private_use_redirects(session_factory):
    store = ClientStore(session_factory, fetch=fake_cimd())
    await store.register(_dcr(redirect_uris=["http://127.0.0.1/callback", "cursor://a.b/cb"]))
    assert await store.get_client("dcr-1") is not None


async def test_ungranted_dcr_clients_are_pruned_after_24h(session_factory, session):
    now = datetime.now()
    old = ClientStore(session_factory, fetch=fake_cimd(), now=lambda: now - timedelta(hours=25))
    await old.register(_dcr(client_id="abandoned"))
    await old.register(_dcr(client_id="in-use"))

    user = User(email="prune@example.com", name="P", password_hash=None)
    session.add(user)
    await session.flush()
    session.add(OAuthGrant(
        user_id=user.id, client_id="in-use", client_name="ChatGPT", client_kind="dcr",
        redirect_host="chatgpt.com", scopes="avery", resource="https://avery.test/mcp",
        refresh_token_hash="r" * 64, refresh_salt="s" * 43,
    ))
    await session.commit()

    store = ClientStore(session_factory, fetch=fake_cimd(), now=lambda: now)
    await store.register(_dcr(client_id="fresh"))
    assert await store.get_client("abandoned") is None
    assert await store.get_client("in-use") is not None
    assert await store.get_client("fresh") is not None


# ------------------------------------------------- the fetch never holds the DB


def _tracking(session_factory):
    """A session factory that counts sessions open right now."""
    from contextlib import asynccontextmanager

    state = {"open": 0}

    @asynccontextmanager
    async def factory():
        state["open"] += 1
        try:
            async with session_factory() as s:
                yield s
        finally:
            state["open"] -= 1

    return factory, state


async def test_no_database_session_is_held_while_fetching(session_factory):
    """A slow metadata host must not pin a pooled connection: the fetch runs
    with no session open."""
    factory, state = _tracking(session_factory)
    inner = fake_cimd()
    seen_open = []

    async def fetch(url):
        seen_open.append(state["open"])
        return await inner(url)

    store = ClientStore(factory, fetch=fetch)
    assert await store.get_client(CLAUDE_CIMD_URL) is not None
    assert seen_open == [0]


async def test_slow_fetch_is_cut_off_at_the_deadline(session_factory):
    import asyncio
    import time

    async def stalls(url):
        await asyncio.sleep(30)

    store = ClientStore(session_factory, fetch=stalls, fetch_deadline=0.05)
    started = time.monotonic()
    assert await store.get_client(CLAUDE_CIMD_URL) is None
    assert time.monotonic() - started < 2


async def test_without_refetch_a_stale_copy_is_used_as_is(session_factory):
    fetch = fake_cimd()
    now = datetime.now()
    await ClientStore(session_factory, fetch=fetch, now=lambda: now).get_client(CLAUDE_CIMD_URL)
    later = ClientStore(session_factory, fetch=fetch, now=lambda: now + timedelta(days=30),
                        refetch_stale=False)
    assert (await later.get_client(CLAUDE_CIMD_URL)).client_name == "Claude"
    assert fetch.calls == 1
