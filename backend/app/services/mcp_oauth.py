"""Avery as an OAuth 2.1 authorization server for its remote MCP endpoint.

`AveryOAuthProvider` implements the MCP SDK's provider protocol; the SDK's
handlers (app/mcp_http.py) do the protocol checks (client, redirect URI,
PKCE) and call into it. The consent decision itself happens on Avery's own
page: `authorize` parks the request and sends the browser to
/connect?request=<id>, and the signed-in user's Allow / Cancel arrive through
`approve` / `deny` (app/routers/oauth.py, cookie only).

All state is in the database (see app/models/oauth.py).
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import AgentToken, OAuthAuthorizationRequest, OAuthGrant
from app.services import oauth_grants
from app.services.agent_auth import _hash
from app.services.oauth_clients import SCOPE, AveryClientInfo, ClientStore

PENDING_TTL = timedelta(minutes=10)
CODE_TTL = timedelta(minutes=5)


class PendingNotFound(Exception):
    """No pending consent request under that id: unknown, expired, or already
    decided."""


def _token(tokens: oauth_grants.IssuedTokens, scopes: list[str]) -> OAuthToken:
    return OAuthToken(
        access_token=tokens.access_token,
        token_type="Bearer",
        expires_in=tokens.expires_in,
        refresh_token=tokens.refresh_token,
        scope=" ".join(scopes),
    )


class AveryOAuthProvider:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        clients: ClientStore,
        *,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._sessions = session_factory
        self._clients = clients
        self._now = now

    # ----------------------------------------------------------------- clients

    async def get_client(self, client_id: str) -> AveryClientInfo | None:
        return await self._clients.get_client(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        await self._clients.register(client_info)

    # --------------------------------------------------------------- authorize

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        expected = settings.mcp_resource()
        if params.resource is not None and params.resource.rstrip("/") != expected:
            raise AuthorizeError(
                error="invalid_request",
                error_description=f"resource must be {expected}",
            )
        now = self._now()
        request_id = secrets.token_urlsafe(32)
        async with self._sessions() as session:
            await _cleanup(session, now)
            session.add(
                OAuthAuthorizationRequest(
                    id=request_id,
                    client_id=client.client_id,
                    client_name=(client.client_name or client.client_id or "")[:200],
                    redirect_uri=str(params.redirect_uri),
                    redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
                    state=params.state,
                    code_challenge=params.code_challenge,
                    scopes=" ".join(params.scopes or [SCOPE]),
                    resource=params.resource,
                    created_at=now,
                    expires_at=now + PENDING_TTL,
                )
            )
            await session.commit()
        return f"{settings.oauth_redirect_base.rstrip('/')}/connect?request={request_id}"

    # ------------------------------------------------------------------- codes

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        async with self._sessions() as session:
            row = await _by_code(session, authorization_code)
        if (
            row is None
            or row.client_id != client.client_id
            or row.user_id is None
            or row.used_at is not None
            or row.code_expires_at is None
            or row.code_expires_at <= self._now()
        ):
            return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=row.scopes.split(),
            expires_at=row.code_expires_at.timestamp(),
            client_id=row.client_id,
            code_challenge=row.code_challenge,
            redirect_uri=AnyUrl(row.redirect_uri),
            redirect_uri_provided_explicitly=row.redirect_uri_provided_explicitly,
            resource=row.resource,
            subject=str(row.user_id),
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        now = self._now()
        digest = _hash(authorization_code.code)
        async with self._sessions() as session:
            row = await _by_code(session, authorization_code.code)
            # Conditional update, so two exchanges racing on one code cannot
            # both succeed.
            claimed = await session.execute(
                update(OAuthAuthorizationRequest)
                .where(
                    OAuthAuthorizationRequest.code_hash == digest,
                    OAuthAuthorizationRequest.used_at.is_(None),
                )
                .values(used_at=now)
            )
            if row is None or row.user_id is None or claimed.rowcount != 1:
                await session.rollback()
                raise TokenError(error="invalid_grant", error_description="authorization code is invalid")
            scopes = row.scopes.split()
            tokens = await oauth_grants.create_grant(
                session,
                user_id=row.user_id,
                client_id=row.client_id,
                client_name=row.client_name,
                client_kind=getattr(client, "kind", "dcr"),
                redirect_uri=row.redirect_uri,
                scopes=scopes,
                resource=row.resource or settings.mcp_resource(),
                now=now,
            )
        return _token(tokens, scopes)

    # ----------------------------------------------------------------- refresh

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        async with self._sessions() as session:
            grant = await oauth_grants.find_by_refresh_token(session, refresh_token, now=self._now())
        if grant is None or grant.client_id != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=grant.client_id,
            scopes=grant.scopes.split(),
            expires_at=None,
            subject=str(grant.user_id),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        now = self._now()
        async with self._sessions() as session:
            grant = await oauth_grants.find_by_refresh_token(session, refresh_token.token, now=now)
            if grant is None or grant.client_id != client.client_id:
                raise TokenError(error="invalid_grant", error_description="refresh token is invalid")
            granted = grant.scopes.split()
            tokens = await oauth_grants.rotate(session, grant, refresh_token.token, now=now)
        return _token(tokens, granted)

    # ------------------------------------------------------------ verification

    async def load_access_token(self, token: str) -> AccessToken | None:
        async with self._sessions() as session:
            return await oauth_grants.resolve_mcp_token(
                session, token, resource=settings.mcp_resource()
            )

    # -------------------------------------------------------------- revocation

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await self.revoke_by_value(token.token)

    async def revoke_by_value(self, token: str) -> None:
        """Revoke the grant behind an access or refresh token (RFC 7009 lets
        either revoke both). Unknown tokens and hand-made agent tokens are
        left alone: those are managed on the Account page."""
        async with self._sessions() as session:
            grant = await oauth_grants.find_by_refresh_token(session, token, now=self._now())
            if grant is None:
                row = (
                    await session.scalars(select(AgentToken).where(AgentToken.token_hash == _hash(token)))
                ).first()
                if row is not None and row.oauth_grant_id is not None:
                    grant = await session.get(OAuthGrant, row.oauth_grant_id)
            if grant is not None and grant.revoked_at is None:
                await oauth_grants.revoke_grant(session, grant)


# ------------------------------------------------------------ consent decision


async def _by_code(session: AsyncSession, code: str) -> OAuthAuthorizationRequest | None:
    rows = await session.scalars(
        select(OAuthAuthorizationRequest).where(OAuthAuthorizationRequest.code_hash == _hash(code))
    )
    return rows.first()


async def _cleanup(session: AsyncSession, now: datetime) -> None:
    """Drop requests nobody decided on in time, used codes, and expired ones."""
    request = OAuthAuthorizationRequest
    await session.execute(
        delete(request).where(
            or_(
                and_(request.user_id.is_(None), request.expires_at < now),
                request.used_at.is_not(None),
                request.code_expires_at < now,
            )
        )
    )


async def load_pending(
    session: AsyncSession, request_id: str, *, now: datetime | None = None
) -> OAuthAuthorizationRequest:
    now = now or datetime.now()
    row = await session.get(OAuthAuthorizationRequest, request_id)
    if row is None or row.user_id is not None or row.expires_at <= now:
        raise PendingNotFound(request_id)
    return row


def describe(row: OAuthAuthorizationRequest | OAuthGrant) -> dict:
    """What the consent page and the Account page show about a client: its
    name, who vouches for that name, and where its codes go."""
    published = row.client_id.startswith("https://")
    if isinstance(row, OAuthGrant):
        redirect_host = row.redirect_host
    else:
        redirect_host = oauth_grants.redirect_host_of(row.redirect_uri)
    return {
        "client_name": row.client_name,
        "identity": "published" if published else "self_declared",
        "publisher_host": urlsplit(row.client_id).hostname if published else None,
        "redirect_host": redirect_host,
    }


async def approve(
    session: AsyncSession, user_id: int, request_id: str, *, now: datetime | None = None
) -> str:
    """The signed-in user allowed it: mint the one-time code and return where
    to send the browser."""
    now = now or datetime.now()
    row = await load_pending(session, request_id, now=now)
    code = secrets.token_urlsafe(32)
    claimed = await session.execute(
        update(OAuthAuthorizationRequest)
        .where(
            OAuthAuthorizationRequest.id == request_id,
            OAuthAuthorizationRequest.user_id.is_(None),
        )
        .values(user_id=user_id, code_hash=_hash(code), code_expires_at=now + CODE_TTL)
    )
    if claimed.rowcount != 1:
        await session.rollback()
        raise PendingNotFound(request_id)
    await session.commit()
    return construct_redirect_uri(
        row.redirect_uri, code=code, state=row.state, iss=settings.mcp_issuer()
    )


async def deny(session: AsyncSession, request_id: str, *, now: datetime | None = None) -> str:
    row = await load_pending(session, request_id, now=now)
    target = construct_redirect_uri(
        row.redirect_uri, error="access_denied", state=row.state, iss=settings.mcp_issuer()
    )
    await session.delete(row)
    await session.commit()
    return target
