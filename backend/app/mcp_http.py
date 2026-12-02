"""The remote MCP server's HTTP surface: discovery, OAuth endpoints, and /mcp.

Everything here answers 404 until `PUBLIC_BASE_URL` is set (read on every
request, so tests can switch it). The OAuth endpoints reuse the MCP SDK's
handlers with Avery's provider (app/services/mcp_oauth.py); the discovery
documents and /oauth/revoke are our own because the SDK's write the issuer
with a trailing slash, do not advertise client ID metadata documents, and
reject public clients at revocation.

See docs/superpowers/specs/2026-12-01-remote-mcp-connector-design.md.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from types import SimpleNamespace

from mcp.server.auth.handlers.authorize import AuthorizationHandler
from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.handlers.token import TokenHandler
from mcp.server.auth.middleware.client_auth import ClientAuthenticator
from mcp.server.auth.routes import cors_middleware
from mcp.server.auth.settings import ClientRegistrationOptions
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.config import settings
from app.services.mcp_oauth import AveryOAuthProvider
from app.services.oauth_clients import SCOPE, AveryClientInfo, ClientStore, default_fetch

WELL_KNOWN_AS = "/.well-known/oauth-authorization-server"
WELL_KNOWN_PRM = "/.well-known/oauth-protected-resource"
AUTH_METHODS = ["none", "client_secret_post", "client_secret_basic"]

_state = SimpleNamespace(provider=None)


def configure(
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    fetch: Callable[[str], Awaitable[AveryClientInfo]] | None = None,
) -> None:
    """Build the provider. With no arguments: the app's database and the real
    client-metadata fetch. Tests pass their own."""
    if session_factory is None:
        from app.database import SessionLocal

        session_factory = SessionLocal
    clients = ClientStore(session_factory, fetch=fetch or default_fetch)
    _state.provider = AveryOAuthProvider(session_factory, clients)


def provider() -> AveryOAuthProvider:
    if _state.provider is None:
        configure()
    return _state.provider


# ------------------------------------------------------------------ discovery


def protected_resource_metadata() -> dict:
    return {
        "resource": settings.mcp_resource(),
        "authorization_servers": [settings.mcp_issuer()],
        "scopes_supported": [SCOPE],
        "bearer_methods_supported": ["header"],
        "resource_name": "Avery",
    }


def authorization_server_metadata() -> dict:
    issuer = settings.mcp_issuer()
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/oauth/authorize",
        "token_endpoint": f"{issuer}/oauth/token",
        "registration_endpoint": f"{issuer}/oauth/register",
        "revocation_endpoint": f"{issuer}/oauth/revoke",
        "scopes_supported": [SCOPE],
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": AUTH_METHODS,
        "revocation_endpoint_auth_methods_supported": AUTH_METHODS,
        "client_id_metadata_document_supported": True,
    }


# -------------------------------------------------------------------- handlers


def _not_found() -> Response:
    return JSONResponse({"detail": "Not Found"}, status_code=404)


Handler = Callable[[Request], Awaitable[Response]]


def _when_enabled(handler: Handler) -> Handler:
    async def guarded(request: Request) -> Response:
        if not settings.mcp_enabled():
            return _not_found()
        return await handler(request)

    return guarded


async def _prm(request: Request) -> Response:
    return JSONResponse(protected_resource_metadata(), headers={"Cache-Control": "no-store"})


async def _as_metadata(request: Request) -> Response:
    return JSONResponse(authorization_server_metadata(), headers={"Cache-Control": "no-store"})


async def _authorize(request: Request) -> Response:
    return await AuthorizationHandler(provider()).handle(request)


async def _token(request: Request) -> Response:
    p = provider()
    return await TokenHandler(p, ClientAuthenticator(p)).handle(request)


async def _register(request: Request) -> Response:
    options = ClientRegistrationOptions(enabled=True, valid_scopes=[SCOPE], default_scopes=[SCOPE])
    return await RegistrationHandler(provider(), options=options).handle(request)


async def _revoke(request: Request) -> Response:
    """RFC 7009. Every client here is public, so there is no client to
    authenticate; whoever holds a token may revoke it. Always 200, so the
    answer says nothing about whether the token existed."""
    form = await request.form()
    token = form.get("token")
    if isinstance(token, str) and token:
        await provider().revoke_by_value(token)
    return JSONResponse({}, headers={"Cache-Control": "no-store"})


def _route(path: str, handler: Handler, methods: list[str], *, cors: bool = True) -> Route:
    endpoint = _when_enabled(handler)
    if cors:
        return Route(path, endpoint=cors_middleware(endpoint, methods + ["OPTIONS"]), methods=methods + ["OPTIONS"])
    return Route(path, endpoint=endpoint, methods=methods)


def routes() -> list[Route]:
    return [
        _route(f"{WELL_KNOWN_PRM}/mcp", _prm, ["GET"]),
        _route(WELL_KNOWN_PRM, _prm, ["GET"]),
        _route(WELL_KNOWN_AS, _as_metadata, ["GET"]),
        # No CORS for authorize: the browser is sent there, it never fetches it.
        _route("/oauth/authorize", _authorize, ["GET", "POST"], cors=False),
        _route("/oauth/token", _token, ["POST"]),
        _route("/oauth/register", _register, ["POST"]),
        _route("/oauth/revoke", _revoke, ["POST"]),
    ]


def install(app) -> None:
    """Register every route on the FastAPI app. Call before the SPA mount, so
    these win over its catch-all."""
    app.router.routes.extend(routes())
