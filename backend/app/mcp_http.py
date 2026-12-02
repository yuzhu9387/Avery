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

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx

from mcp.server.auth.handlers.authorize import AuthorizationHandler
from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.handlers.token import TokenHandler
from mcp.server.auth.middleware.auth_context import AuthContextMiddleware
from mcp.server.auth.middleware.bearer_auth import BearerAuthBackend, RequireAuthMiddleware
from mcp.server.auth.middleware.client_auth import ClientAuthenticator
from mcp.server.auth.routes import cors_middleware
from mcp.server.auth.provider import ProviderTokenVerifier
from mcp.server.auth.settings import ClientRegistrationOptions
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from pydantic import AnyHttpUrl
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from app.config import settings
from app.services.mcp_oauth import AveryOAuthProvider
from app.services.oauth_clients import SCOPE, AveryClientInfo, ClientStore, default_fetch

WELL_KNOWN_AS = "/.well-known/oauth-authorization-server"
WELL_KNOWN_PRM = "/.well-known/oauth-protected-resource"
AUTH_METHODS = ["none", "client_secret_post", "client_secret_basic"]

_state = SimpleNamespace(provider=None, token_provider=None, manager=None)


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
    fetch = fetch or default_fetch
    _state.provider = AveryOAuthProvider(session_factory, ClientStore(session_factory, fetch=fetch))
    # The token endpoint never fetches client metadata: a refresh must not
    # wait on, or fail because of, the client's website.
    _state.token_provider = AveryOAuthProvider(
        session_factory, ClientStore(session_factory, fetch=fetch, refetch_stale=False)
    )


def provider() -> AveryOAuthProvider:
    if _state.provider is None:
        configure()
    return _state.provider


def token_provider() -> AveryOAuthProvider:
    if _state.token_provider is None:
        configure()
    return _state.token_provider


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
    p = token_provider()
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


# ------------------------------------------------------------------------ /mcp


@asynccontextmanager
async def running() -> AsyncIterator[None]:
    """Run the streamable-HTTP session manager for as long as the app runs.

    A manager can be started only once, so each start builds a new one; the
    app's lifespan uses this, and so do tests (which never run the lifespan).
    """
    import mcp_server.tools  # noqa: F401  -- registers every tool on shared.mcp
    from mcp_server.shared import mcp

    manager = StreamableHTTPSessionManager(
        # MCPServer exposes its session manager only via streamable_http_app(),
        # whose middleware we replace with our own door; build one directly.
        app=mcp._lowlevel_server,
        stateless=True,
        json_response=True,
        # Host and Origin are checked by McpEndpoint before auth, against our
        # own settings, so the transport's own copy of that check stays off.
        security_settings=None,
    )
    async with manager.run():
        _state.manager = manager
        try:
            yield
        finally:
            _state.manager = None


def _host_ok(host: str) -> bool:
    """Host names are case-insensitive and a default port is the same host, so
    `AVERY.example.com:443` is `avery.example.com`."""
    host = host.strip().lower()
    for default_port in (":443", ":80"):
        if host.endswith(default_port):
            host = host[: -len(default_port)]
    return _matches(host, [entry.lower() for entry in settings.mcp_allowed_host_list()])


def _matches(value: str, allowed: list[str]) -> bool:
    for entry in allowed:
        if entry.endswith(":*"):
            if value == entry[:-2] or value.startswith(entry[:-1]):
                return True
        elif value == entry:
            return True
    return False


def _allowed_origins() -> list[str]:
    origins = [settings.mcp_issuer()]
    if settings.mcp_base_is_local():
        origins += ["http://localhost:*", "http://127.0.0.1:*"]
    return origins


class _ManagerApp:
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await _state.manager.handle_request(scope, receive, send)


class McpEndpoint:
    """POST /mcp. In order: off → 404; not POST → 405 (stateless: no SSE
    stream to GET, no session to DELETE); wrong Host → 421; foreign Origin →
    403; then bearer auth (401 with a resource_metadata pointer) and the MCP
    request itself. Host and Origin come before auth so an unauthenticated
    smoke test already reveals a proxy that rewrites Host."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        response: Response | None = None
        if not settings.mcp_enabled():
            response = _not_found()
        elif request.method != "POST":
            response = JSONResponse({"detail": "Method Not Allowed"}, status_code=405, headers={"Allow": "POST"})
        elif not _host_ok(request.headers.get("host", "")):
            response = Response("Invalid Host header", status_code=421)
        elif "origin" in request.headers and not _matches(request.headers["origin"], _allowed_origins()):
            response = Response("Invalid Origin header", status_code=403)
        elif _state.manager is None:
            response = Response("MCP server is not running", status_code=503)
        if response is not None:
            await response(scope, receive, send)
            return

        metadata_url = AnyHttpUrl(f"{settings.mcp_issuer()}{WELL_KNOWN_PRM}/mcp")
        app = AuthenticationMiddleware(
            AuthContextMiddleware(RequireAuthMiddleware(_ManagerApp(), [SCOPE], metadata_url)),
            backend=BearerAuthBackend(ProviderTokenVerifier(provider())),
        )
        await app(scope, receive, send)


def _remote_client_factory(app) -> Callable[[str], object]:
    """How a tool call reaches Avery: in-process, through the same FastAPI
    app and so every router-level guard, as the caller's own token."""
    from mcp_server.client import AveryClient

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)

    def factory(token: str) -> AveryClient:
        return AveryClient(base_url="http://avery.internal", token=token, transport=transport, remote=True)

    return factory


def routes() -> list[Route]:
    return [
        Route("/mcp", endpoint=McpEndpoint()),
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
    from mcp_server import shared

    app.router.routes.extend(routes())
    shared.configure_remote_client(_remote_client_factory(app))
