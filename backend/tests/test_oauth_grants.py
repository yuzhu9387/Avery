"""Grants: one user's approval of one OAuth client, with an hourly access
token (an agent_tokens row) and a non-expiring, rotating refresh token."""

from datetime import datetime, timedelta

import pytest

from app.models import AgentToken, OAuthGrant, User
from app.services import agent_auth, oauth_grants

RESOURCE = "https://avery.test/mcp"
CLAUDE = dict(client_id="https://claude.ai/oauth/meta", client_name="Claude", client_kind="cimd",
              redirect_uri="https://claude.ai/api/mcp/auth_callback")


async def _user(session, email="grant@example.com") -> User:
    user = User(email=email, name="G", password_hash=None)
    session.add(user)
    await session.flush()
    return user


async def _grant(session, user, *, now=None, **client):
    fields = {**CLAUDE, **client}
    return await oauth_grants.create_grant(
        session, user_id=user.id, scopes=["avery"], resource=RESOURCE, now=now, **fields
    )


async def _live(session, user):
    return await oauth_grants.list_live(session, user.id)


async def test_create_grant_issues_working_tokens(session):
    user = await _user(session)
    issued = await _grant(session, user)

    assert issued.expires_in == 3600
    row = await agent_auth.resolve(session, issued.access_token)
    assert row is not None and row.user_id == user.id
    assert row.name == "Claude (OAuth)"
    assert row.workspace == "personal"
    assert timedelta(minutes=59) < row.expires_at - datetime.now() <= timedelta(hours=1)
    (grant,) = await _live(session, user)
    assert grant.redirect_host == "claude.ai"
    assert await oauth_grants.find_by_refresh_token(session, issued.refresh_token) == grant


@pytest.mark.parametrize(
    ("uri", "host"),
    [
        ("https://claude.ai/api/mcp/auth_callback", "claude.ai"),
        ("http://localhost:4321/callback", None),
        ("cursor://anysphere.cursor-retrieval/cb", None),
    ],
)
def test_redirect_host_of(uri, host):
    assert oauth_grants.redirect_host_of(uri) == host


async def test_reconnect_same_client_id_replaces_grant(session):
    user = await _user(session)
    first = await _grant(session, user)
    second = await _grant(session, user)
    assert len(await _live(session, user)) == 1
    assert await agent_auth.resolve(session, first.access_token) is None
    assert await oauth_grants.find_by_refresh_token(session, first.refresh_token) is None
    assert await agent_auth.resolve(session, second.access_token) is not None


async def test_reconnect_same_app_replaces_grant_even_with_new_client_id(session):
    user = await _user(session)
    first = await _grant(session, user, client_id="dcr-a", client_kind="dcr")
    await _grant(session, user, client_id="dcr-b", client_kind="dcr")
    (live,) = await _live(session, user)
    assert live.client_id == "dcr-b"
    assert await agent_auth.resolve(session, first.access_token) is None


async def test_different_apps_keep_separate_grants(session):
    user = await _user(session)
    await _grant(session, user)
    await _grant(session, user, client_id="dcr-gpt", client_name="ChatGPT", client_kind="dcr",
                 redirect_uri="https://chatgpt.com/connector_platform_oauth_redirect")
    assert {g.client_name for g in await _live(session, user)} == {"Claude", "ChatGPT"}


async def test_device_app_grants_are_not_replaced(session):
    """Claude Code's client id is the same on every machine; connecting a
    second machine must not sign out the first."""
    user = await _user(session)
    code = dict(client_id="https://claude.ai/oauth/claude-code-client-metadata",
                client_name="Claude Code", redirect_uri="http://localhost:5001/callback")
    laptop = await _grant(session, user, **code)
    await _grant(session, user, **{**code, "redirect_uri": "http://localhost:6002/callback"})
    assert len(await _live(session, user)) == 2
    assert await agent_auth.resolve(session, laptop.access_token) is not None


async def test_other_users_grants_are_untouched(session):
    alice, bob = await _user(session, "a@example.com"), await _user(session, "b@example.com")
    bobs = await _grant(session, bob)
    await _grant(session, alice)
    assert await agent_auth.resolve(session, bobs.access_token) is not None


async def test_rotate_issues_new_pair_and_old_refresh_works_only_in_grace(session):
    user = await _user(session)
    t0 = datetime.now()
    issued = await _grant(session, user, now=t0)
    grant = await oauth_grants.find_by_refresh_token(session, issued.refresh_token, now=t0)

    rotated = await oauth_grants.rotate(session, grant, issued.refresh_token, now=t0)
    assert rotated.refresh_token != issued.refresh_token
    assert rotated.access_token != issued.access_token
    find = oauth_grants.find_by_refresh_token
    assert await find(session, rotated.refresh_token, now=t0 + timedelta(days=400)) == grant
    assert await find(session, issued.refresh_token, now=t0 + timedelta(seconds=60)) == grant
    assert await find(session, issued.refresh_token, now=t0 + timedelta(seconds=121)) is None


async def test_rotate_keeps_live_access_tokens_and_deletes_expired_ones(session):
    user = await _user(session)
    t0 = datetime.now() - timedelta(hours=2)
    first = await _grant(session, user, now=t0)                      # expired an hour ago
    grant = (await _live(session, user))[0]
    second = await oauth_grants.rotate(session, grant, first.refresh_token,
                                       now=datetime.now() - timedelta(minutes=1))
    await oauth_grants.rotate(session, grant, second.refresh_token)

    rows = (await session.scalars(
        AgentToken.__table__.select().where(AgentToken.oauth_grant_id == grant.id)
    )).all()
    assert len(rows) == 2                                             # the expired one is gone
    assert await agent_auth.resolve(session, first.access_token) is None
    assert await agent_auth.resolve(session, second.access_token) is not None


async def test_revoked_grant_has_no_refresh_and_no_access(session):
    user = await _user(session)
    issued = await _grant(session, user)
    (grant,) = await _live(session, user)
    await oauth_grants.revoke_grant(session, grant)
    assert await oauth_grants.find_by_refresh_token(session, issued.refresh_token) is None
    assert await agent_auth.resolve(session, issued.access_token) is None
    assert await _live(session, user) == []


async def test_revoke_for_user_only_revokes_own_grants(session):
    alice, bob = await _user(session, "a2@example.com"), await _user(session, "b2@example.com")
    await _grant(session, bob)
    (bobs,) = await _live(session, bob)
    assert await oauth_grants.revoke_for_user(session, alice.id, bobs.id) is False
    assert await oauth_grants.revoke_for_user(session, bob.id, bobs.id) is True
    assert await oauth_grants.revoke_for_user(session, bob.id, bobs.id) is False


async def test_revoking_an_access_token_row_revokes_its_grant(session):
    user = await _user(session)
    issued = await _grant(session, user)
    row = await agent_auth.resolve(session, issued.access_token)
    assert await agent_auth.revoke(session, user, row.id) is True
    assert await oauth_grants.find_by_refresh_token(session, issued.refresh_token) is None


async def test_resolve_mcp_token_accepts_oauth_tokens(session):
    user = await _user(session)
    issued = await _grant(session, user)
    token = await oauth_grants.resolve_mcp_token(session, issued.access_token, resource=RESOURCE)
    assert token.client_id == CLAUDE["client_id"]
    assert token.scopes == ["avery"]
    assert token.subject == str(user.id)
    assert token.resource == RESOURCE
    assert token.expires_at is not None and token.expires_at > datetime.now().timestamp()


async def test_resolve_mcp_token_accepts_hand_made_agent_tokens(session):
    user = await _user(session)
    row, plaintext = await agent_auth.issue(session, user, name="bot", workspace="personal")
    token = await oauth_grants.resolve_mcp_token(session, plaintext, resource=RESOURCE)
    assert token.client_id == f"agent-token:{row.id}"
    assert token.expires_at is None
    assert token.subject == str(user.id)


@pytest.mark.parametrize("case", ["revoked", "expired", "other_workspace", "grant_revoked", "other_resource", "unknown"])
async def test_resolve_mcp_token_refuses(session, case):
    user = await _user(session)
    if case == "revoked":
        row, token = await agent_auth.issue(session, user, name="x", workspace="personal")
        await agent_auth.revoke(session, user, row.id)
    elif case == "expired":
        token = (await _grant(session, user, now=datetime.now() - timedelta(hours=2))).access_token
    elif case == "other_workspace":
        _, token = await agent_auth.issue(session, user, name="x", workspace="work")
    elif case == "grant_revoked":
        token = (await _grant(session, user)).access_token
        grant = (await _live(session, user))[0]
        grant.revoked_at = datetime.now()   # grant revoked without touching its tokens
        await session.commit()
    elif case == "other_resource":
        token = (await _grant(session, user)).access_token
        await session.execute(
            OAuthGrant.__table__.update().values(resource="https://elsewhere.test/mcp")
        )
        await session.commit()
    else:
        token = "nope"
    assert await oauth_grants.resolve_mcp_token(session, token, resource=RESOURCE) is None


async def test_token_minted_across_a_revoke_does_not_survive_it(session):
    """A refresh that loaded the grant just before a revoke can commit a fresh
    access token afterwards, with revoked_at still NULL. It must not work."""
    user = await _user(session)
    await _grant(session, user)
    (grant,) = await _live(session, user)
    grant.revoked_at = datetime.now()          # the revoke landed...
    await session.commit()
    _, late = await agent_auth.issue(          # ...then the racing refresh's insert
        session, user, name="Claude (OAuth)", workspace="personal",
        expires_at=datetime.now() + timedelta(hours=1), oauth_grant_id=grant.id,
    )
    assert await agent_auth.resolve(session, late) is None


async def test_retry_with_the_previous_token_returns_the_same_refresh_token(session):
    """A refresh whose response was lost is retried with the old token; the
    retry must hand back the token the first rotation issued, not a new one
    that would leave the first dead."""
    user = await _user(session)
    t0 = datetime.now()
    issued = await _grant(session, user, now=t0)
    grant = await oauth_grants.find_by_refresh_token(session, issued.refresh_token, now=t0)
    first = await oauth_grants.rotate(session, grant, issued.refresh_token, now=t0)
    retry = await oauth_grants.rotate(session, grant, issued.refresh_token, now=t0 + timedelta(seconds=30))
    assert retry.refresh_token == first.refresh_token
    assert retry.access_token != first.access_token
    far = t0 + timedelta(days=30)
    assert await oauth_grants.find_by_refresh_token(session, first.refresh_token, now=far) == grant


async def test_rotation_successor_is_not_guessable_without_the_grant(session):
    """Two grants rotating the same-looking token get different successors:
    the chain depends on a per-grant secret, so a stolen refresh token cannot
    be used to compute the next one."""
    alice, bob = await _user(session, "s1@example.com"), await _user(session, "s2@example.com")
    a = await _grant(session, alice)
    b = await _grant(session, bob)
    ga = await oauth_grants.find_by_refresh_token(session, a.refresh_token)
    gb = await oauth_grants.find_by_refresh_token(session, b.refresh_token)
    assert ga.refresh_salt != gb.refresh_salt
    assert len(ga.refresh_salt) >= 40
