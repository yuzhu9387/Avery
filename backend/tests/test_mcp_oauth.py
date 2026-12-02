"""Avery's OAuth authorization server provider, driven directly: authorize →
consent decision → code exchange → refresh → revoke."""

import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from mcp.server.auth.provider import AuthorizationParams, AuthorizeError, TokenError
from pydantic import AnyUrl

from app.config import settings
from app.models import OAuthAuthorizationRequest, User
from app.services import agent_auth, oauth_grants
from app.services.mcp_oauth import AveryOAuthProvider, PendingNotFound, approve, deny, load_pending
from app.services.oauth_clients import ClientStore
from tests.oauth_helpers import CLAUDE_CALLBACK, CLAUDE_CIMD_URL, claude_doc, fake_cimd, pkce_pair

BASE = "https://avery.test"


@pytest.fixture(autouse=True)
def _remote_settings(monkeypatch):
    monkeypatch.setattr(settings, "public_base_url", BASE)
    monkeypatch.setattr(settings, "oauth_redirect_base", BASE)


@pytest.fixture
def provider(session_factory):
    docs = {CLAUDE_CIMD_URL: claude_doc(),
            "https://other.example/meta": claude_doc(client_id="https://other.example/meta",
                                                     client_name="Other")}
    return AveryOAuthProvider(session_factory, ClientStore(session_factory, fetch=fake_cimd(docs)))


@pytest.fixture
async def user(session):
    u = User(email="owner@example.com", name="O", password_hash=None)
    session.add(u)
    await session.commit()
    return u


def _params(challenge, *, resource=f"{BASE}/mcp", state="st-1", scopes=("avery",)):
    return AuthorizationParams(
        state=state, scopes=list(scopes) if scopes else None, code_challenge=challenge,
        redirect_uri=AnyUrl(CLAUDE_CALLBACK), redirect_uri_provided_explicitly=True,
        resource=resource,
    )


def _query(url):
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


async def _authorize(provider, **kw):
    client = await provider.get_client(CLAUDE_CIMD_URL)
    _, challenge = pkce_pair()
    url = await provider.authorize(client, _params(challenge, **kw))
    return client, _query(url)["request"], url


async def _code(provider, session, user, **kw):
    client, request_id, _ = await _authorize(provider, **kw)
    redirect = await approve(session, user.id, request_id)
    return client, _query(redirect)["code"], redirect


# ------------------------------------------------------------------ authorize


@pytest.mark.parametrize("resource", ["https://evil.example/mcp", f"{BASE}/other", BASE])
async def test_authorize_rejects_a_foreign_resource(provider, resource):
    client = await provider.get_client(CLAUDE_CIMD_URL)
    with pytest.raises(AuthorizeError) as caught:
        await provider.authorize(client, _params("c" * 43, resource=resource))
    assert caught.value.error == "invalid_request"


@pytest.mark.parametrize("resource", [f"{BASE}/mcp", f"{BASE}/mcp/", None])
async def test_authorize_accepts_our_resource_or_none(provider, resource):
    client = await provider.get_client(CLAUDE_CIMD_URL)
    url = await provider.authorize(client, _params("c" * 43, resource=resource))
    assert url.startswith(f"{BASE}/connect?request=")


async def test_authorize_stores_a_pending_request(provider, session):
    _, request_id, _ = await _authorize(provider, scopes=None)
    row = await load_pending(session, request_id)
    assert row.client_id == CLAUDE_CIMD_URL
    assert row.client_name == "Claude"
    assert row.redirect_uri == CLAUDE_CALLBACK
    assert row.scopes == "avery"          # no scopes requested → avery
    assert row.state == "st-1"
    assert timedelta(minutes=9) < row.expires_at - datetime.now() <= timedelta(minutes=10)


# -------------------------------------------------------------------- consent


async def test_approve_then_exchange_returns_bearer_tokens(provider, session, user):
    client, code, redirect = await _code(provider, session, user)
    assert redirect.startswith(CLAUDE_CALLBACK + "?")
    query = _query(redirect)
    assert query["state"] == "st-1" and query["iss"] == BASE

    loaded = await provider.load_authorization_code(client, code)
    assert loaded.subject == str(user.id)
    assert str(loaded.redirect_uri) == CLAUDE_CALLBACK
    token = await provider.exchange_authorization_code(client, loaded)
    assert token.token_type == "Bearer"
    assert token.scope == "avery"
    assert token.expires_in == 3600
    assert token.refresh_token
    row = await agent_auth.resolve(session, token.access_token)
    assert row.user_id == user.id


async def test_code_is_single_use(provider, session, user):
    client, code, _ = await _code(provider, session, user)
    loaded = await provider.load_authorization_code(client, code)
    await provider.exchange_authorization_code(client, loaded)
    assert await provider.load_authorization_code(client, code) is None
    with pytest.raises(TokenError):
        await provider.exchange_authorization_code(client, loaded)


async def test_expired_code_is_refused(provider, session, user):
    client, request_id, _ = await _authorize(provider)
    redirect = await approve(session, user.id, request_id, now=datetime.now() - timedelta(minutes=6))
    assert await provider.load_authorization_code(client, _query(redirect)["code"]) is None


async def test_code_of_another_client_is_refused(provider, session, user):
    _, code, _ = await _code(provider, session, user)
    other = await provider.get_client("https://other.example/meta")
    assert await provider.load_authorization_code(other, code) is None


async def test_pending_expires_after_10_minutes(provider, session):
    _, request_id, _ = await _authorize(provider)
    with pytest.raises(PendingNotFound):
        await load_pending(session, request_id, now=datetime.now() + timedelta(minutes=11))


async def test_approve_twice_fails(provider, session, user):
    _, request_id, _ = await _authorize(provider)
    await approve(session, user.id, request_id)
    with pytest.raises(PendingNotFound):
        await approve(session, user.id, request_id)


async def test_unknown_request_is_not_found(session, user):
    with pytest.raises(PendingNotFound):
        await approve(session, user.id, "nope")


async def test_deny_returns_access_denied_and_deletes(provider, session):
    _, request_id, _ = await _authorize(provider)
    redirect = await deny(session, request_id)
    query = _query(redirect)
    assert query == {"error": "access_denied", "state": "st-1", "iss": BASE}
    assert await session.get(OAuthAuthorizationRequest, request_id) is None


# -------------------------------------------------------------- refresh/revoke


async def _tokens(provider, session, user):
    client, code, _ = await _code(provider, session, user)
    loaded = await provider.load_authorization_code(client, code)
    return client, await provider.exchange_authorization_code(client, loaded)


async def test_refresh_through_provider_rotates(provider, session, user):
    client, first = await _tokens(provider, session, user)
    refresh = await provider.load_refresh_token(client, first.refresh_token)
    assert refresh.subject == str(user.id) and refresh.scopes == ["avery"]
    second = await provider.exchange_refresh_token(client, refresh, ["avery"])
    assert second.refresh_token != first.refresh_token
    assert second.expires_in == 3600
    assert await agent_auth.resolve(session, second.access_token) is not None


async def test_refresh_with_another_clients_token_is_refused(provider, session, user):
    _, tokens = await _tokens(provider, session, user)
    other = await provider.get_client("https://other.example/meta")
    assert await provider.load_refresh_token(other, tokens.refresh_token) is None


@pytest.mark.parametrize("which", ["access", "refresh"])
async def test_revoke_by_either_token_revokes_the_grant(provider, session, user, which):
    client, tokens = await _tokens(provider, session, user)
    await provider.revoke_by_value(getattr(tokens, f"{which}_token"))
    assert await provider.load_refresh_token(client, tokens.refresh_token) is None
    assert await provider.load_access_token(tokens.access_token) is None


async def test_revoke_by_value_ignores_unknown_and_hand_made_tokens(provider, session, user):
    _, plaintext = await agent_auth.issue(session, user, name="bot", workspace="personal")
    await provider.revoke_by_value("nope")
    await provider.revoke_by_value(plaintext)
    assert await provider.load_access_token(plaintext) is not None


async def test_load_access_token_uses_the_configured_resource(provider, session, user):
    _, tokens = await _tokens(provider, session, user)
    loaded = await provider.load_access_token(tokens.access_token)
    assert loaded.resource == f"{BASE}/mcp"
    assert loaded.expires_at > time.time()
    assert (await oauth_grants.list_live(session, user.id))[0].client_name == "Claude"
