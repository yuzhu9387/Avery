"""OAuth grants: one user's approval of one client.

A grant owns a refresh token that never expires and rotates on every use. Its
access tokens are ordinary `agent_tokens` rows that point back at the grant
and expire after `MCP_ACCESS_TOKEN_TTL_SECONDS`, so everything that already
guards agent tokens (per-user scoping, the workspace check, the refusal on
human-only routes, revocation) guards OAuth clients too.

Reconnecting a web-hosted client (claude.ai, chatgpt.com) replaces the user's
earlier grant for that app instead of leaving a never-expiring grant behind
each time: such a client holds one connection per account, and DCR clients
register a new id on every reconnect, so matching by name and host as well as
id is what keeps grants from piling up. Apps on the user's device (loopback
or private-use redirects, e.g. Claude Code) are not replaced: the same client
id legitimately runs on several machines. Those show on the Account page,
where the user can disconnect stale ones.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from mcp.server.auth.provider import AccessToken
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AgentToken, OAuthGrant
from app.services import agent_auth
from app.services.agent_auth import _hash

SCOPE = "avery"
SUPPORTED_WORKSPACE = "personal"  # same value as app.deps.SUPPORTED_WORKSPACE
REFRESH_GRACE = timedelta(minutes=2)


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int


def _successor(salt: str, token: str) -> str:
    """The refresh token that follows `token` in this grant's chain.

    Deterministic, so two refreshes racing with the same token, or a retry
    after a lost response, all receive the same next token instead of each
    invalidating the other's. Keyed by the grant's secret salt, so knowing a
    token does not reveal its successor."""
    digest = hmac.new(salt.encode(), token.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def redirect_host_of(redirect_uri: str) -> str | None:
    """The web host a grant's codes go to, or None for an app on the user's
    device (loopback HTTP or a private-use scheme)."""
    parts = urlsplit(redirect_uri)
    if parts.scheme.lower() == "https":
        return parts.hostname
    return None


async def _mint_access(session: AsyncSession, grant: OAuthGrant, now: datetime) -> tuple[str, int]:
    ttl = settings.mcp_access_token_ttl_seconds
    _, plaintext = await agent_auth.issue(
        session,
        grant.user_id,
        name=f"{grant.client_name} (OAuth)"[:120],
        workspace=SUPPORTED_WORKSPACE,
        expires_at=now + timedelta(seconds=ttl),
        oauth_grant_id=grant.id,
        commit=False,
    )
    return plaintext, ttl


async def _revoke(session: AsyncSession, grant: OAuthGrant, now: datetime) -> None:
    grant.revoked_at = now
    await session.execute(
        update(AgentToken)
        .where(AgentToken.oauth_grant_id == grant.id, AgentToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def create_grant(
    session: AsyncSession,
    *,
    user_id: int,
    client_id: str,
    client_name: str,
    client_kind: str,
    redirect_uri: str,
    scopes: list[str],
    resource: str,
    now: datetime | None = None,
) -> IssuedTokens:
    now = now or datetime.now()
    host = redirect_host_of(redirect_uri)
    if host is not None:
        same_app = or_(
            OAuthGrant.client_id == client_id,
            and_(OAuthGrant.client_name == client_name, OAuthGrant.redirect_host == host),
        )
        earlier = await session.scalars(
            select(OAuthGrant).where(
                OAuthGrant.user_id == user_id, OAuthGrant.revoked_at.is_(None), same_app
            )
        )
        for old in earlier.all():
            await _revoke(session, old, now)

    refresh = secrets.token_urlsafe(32)
    grant = OAuthGrant(
        user_id=user_id,
        client_id=client_id,
        client_name=client_name[:200],
        client_kind=client_kind,
        redirect_host=host,
        scopes=" ".join(scopes),
        resource=resource,
        refresh_token_hash=_hash(refresh),
        refresh_salt=secrets.token_urlsafe(32),
        created_at=now,
        last_used_at=now,
    )
    session.add(grant)
    await session.flush()
    access, ttl = await _mint_access(session, grant, now)
    await session.commit()
    return IssuedTokens(access_token=access, refresh_token=refresh, expires_in=ttl)


async def find_by_refresh_token(
    session: AsyncSession, token: str, *, now: datetime | None = None
) -> OAuthGrant | None:
    """The live grant whose current refresh token this is, or whose previous
    one it is within REFRESH_GRACE of the rotation (a refresh response that
    never reached the client)."""
    if not token:
        return None
    now = now or datetime.now()
    digest = _hash(token)
    current = await session.scalars(
        select(OAuthGrant).where(
            OAuthGrant.refresh_token_hash == digest, OAuthGrant.revoked_at.is_(None)
        )
    )
    grant = current.first()
    if grant is not None:
        return grant
    previous = await session.scalars(
        select(OAuthGrant).where(
            OAuthGrant.prev_refresh_token_hash == digest,
            OAuthGrant.revoked_at.is_(None),
            OAuthGrant.refresh_rotated_at >= now - REFRESH_GRACE,
        )
    )
    return previous.first()


async def rotate(
    session: AsyncSession,
    grant: OAuthGrant,
    presented: str,
    *,
    now: datetime | None = None,
) -> IssuedTokens:
    """A new access token, and the refresh token that follows `presented`.

    Presenting the current token advances the chain (it becomes "previous",
    still accepted for REFRESH_GRACE). Presenting the previous token within
    the grace window is a retry of that same step: the successor is already
    current, so it is returned again and nothing advances. Either way, two
    overlapping refreshes end up holding the same, valid refresh token.
    Access tokens still within their hour stay valid; expired ones are
    cleared out."""
    now = now or datetime.now()
    digest = _hash(presented)
    successor = _successor(grant.refresh_salt, presented)
    if digest == grant.refresh_token_hash:
        grant.prev_refresh_token_hash = digest
        grant.refresh_token_hash = _hash(successor)
        grant.refresh_rotated_at = now
    grant.last_used_at = now
    await session.execute(
        delete(AgentToken).where(
            AgentToken.oauth_grant_id == grant.id, AgentToken.expires_at <= now
        )
    )
    access, ttl = await _mint_access(session, grant, now)
    await session.commit()
    return IssuedTokens(access_token=access, refresh_token=successor, expires_in=ttl)


async def revoke_grant(
    session: AsyncSession, grant: OAuthGrant, *, now: datetime | None = None
) -> None:
    await _revoke(session, grant, now or datetime.now())
    await session.commit()


async def revoke_for_user(session: AsyncSession, user_id: int, grant_id: int) -> bool:
    """True if a live grant of this user's was revoked; False for missing,
    already revoked, or someone else's (same shape as agent_auth.revoke)."""
    grant = await session.get(OAuthGrant, grant_id)
    if grant is None or grant.user_id != user_id or grant.revoked_at is not None:
        return False
    await revoke_grant(session, grant)
    return True


async def list_live(session: AsyncSession, user_id: int) -> list[OAuthGrant]:
    rows = await session.scalars(
        select(OAuthGrant)
        .where(OAuthGrant.user_id == user_id, OAuthGrant.revoked_at.is_(None))
        .order_by(OAuthGrant.created_at.desc(), OAuthGrant.id.desc())
    )
    return list(rows.all())


async def resolve_mcp_token(
    session: AsyncSession, token: str, *, resource: str
) -> AccessToken | None:
    """Who a bearer token at /mcp is: an OAuth access token issued for this
    resource, or a hand-made agent token (for bots without a browser). Both
    must be live and in the supported workspace (fail closed, like
    app.deps.get_current_user)."""
    row = await agent_auth.resolve(session, token)
    if row is None or row.workspace != SUPPORTED_WORKSPACE:
        return None
    if row.oauth_grant_id is not None:
        grant = await session.get(OAuthGrant, row.oauth_grant_id)
        if (
            grant is None
            or grant.revoked_at is not None
            or grant.resource.rstrip("/") != resource.rstrip("/")
        ):
            return None
        client_id = grant.client_id
    else:
        client_id = f"agent-token:{row.id}"
    return AccessToken(
        token=token,
        client_id=client_id,
        scopes=[SCOPE],
        expires_at=int(row.expires_at.timestamp()) if row.expires_at else None,
        resource=resource,
        subject=str(row.user_id),
    )
