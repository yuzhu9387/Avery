"""OAuth clients of the remote MCP server: who may ask, and how we know them.

Any MCP client may ask to connect; the user decides on the consent page. Two
ways for a client to say who it is:

- **Client ID Metadata Document (CIMD)**: the `client_id` is an HTTPS URL and
  the client's name and redirect URIs are the JSON document served there.
  Preferred by the MCP spec, and what Claude uses when we advertise it.
- **Dynamic Client Registration (DCR)**: the client POSTs its metadata to
  /oauth/register and gets a random id. What most other clients use today.

Either way every redirect URI must pass `redirect_uri_allowed`, and both kinds
are stored in `oauth_clients` so that a token refresh never depends on
reaching the client's website (a cold Cloud Run instance has no memory, and a
refresh that fails forces the user to reconnect).

Fetching a metadata document means this server makes a request to a URL a
stranger chose, so `fetch_client_metadata` refuses anything that is not plain
HTTPS on 443 to a host whose every address is public (SSRF). On Cloud Run the
remaining internal target, the metadata server, also refuses requests that
lack `Metadata-Flavor: Google`, which we never send.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

import httpx
from mcp.server.auth.provider import RegistrationError
from mcp.shared.auth import InvalidRedirectUriError, OAuthClientInformationFull
from pydantic import AnyUrl
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.models import OAuthClient, OAuthGrant

SCOPE = "avery"
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
# Schemes that must never receive an authorization code: `http` except to
# loopback (anyone on the path could read it); the ones a browser would run,
# render or read locally instead of handing to an app; network protocols that
# would carry the code to a remote host; and the OS/browser handlers (mail,
# phone, settings, extensions) that are not an MCP client. Anything else is
# treated as an app's own private-use scheme (RFC 8252 §7.1), which the
# consent page describes as "an app on this device".
REFUSED_SCHEMES = {
    "http", "javascript", "data", "file", "vbscript", "about", "blob",
    "ftp", "ftps", "ws", "wss", "gopher", "ldap", "ssh", "sftp", "smb", "nfs",
    "mailto", "tel", "sms", "mms", "facetime", "callto", "skype",
    "view-source", "filesystem", "chrome", "chrome-extension", "edge",
    "moz-extension", "resource", "intent", "jar", "ms-msdt", "ms-settings",
    "search-ms",
}

CIMD_MAX_BYTES = 65_536
CIMD_TIMEOUT_SECONDS = 5.0
CIMD_REFRESH_AFTER = timedelta(hours=24)
# The whole fetch, not per read: a host trickling one byte at a time must not
# hold a request open for long.
CIMD_FETCH_DEADLINE_SECONDS = 8.0
DCR_PRUNE_AFTER = timedelta(hours=24)


class ClientMetadataError(Exception):
    """A client metadata URL we refuse to fetch, or a document we refuse."""


# ------------------------------------------------------------ redirect policy


def redirect_uri_allowed(uri: str) -> bool:
    """HTTPS with a host, loopback HTTP on any port, or a private-use scheme
    (RFC 8252 §7.1, e.g. `cursor://…`) that a browser will not run itself.
    Never a fragment.

    Loopback and private-use schemes deliver the code to an app on the user's
    own device, which is safer against a remote attacker than an HTTPS
    redirect, and real clients (Claude Code, VS Code, Cursor) depend on them.
    """
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    scheme = parts.scheme.lower()
    if not scheme or parts.fragment or " " in uri:
        return False
    if scheme == "https":
        return bool(parts.hostname)
    if scheme == "http":
        return parts.hostname in LOOPBACK_HOSTS
    return scheme not in REFUSED_SCHEMES


def _is_loopback(parts) -> bool:
    return parts.scheme.lower() == "http" and parts.hostname in LOOPBACK_HOSTS


def redirect_uri_matches(registered: str, requested: str) -> bool:
    """Exact match, except that a loopback URI matches with any port (RFC 8252
    §7.3): native clients bind a free port per sign-in."""
    if registered == requested:
        return True
    reg, req = urlsplit(registered), urlsplit(requested)
    if not (_is_loopback(reg) and _is_loopback(req)):
        return False
    return (reg.hostname, reg.path, reg.query) == (req.hostname, req.path, req.query)


class AveryClientInfo(OAuthClientInformationFull):
    """The SDK's client model, plus how we came to know the client, and a
    redirect check that lets loopback URIs differ by port."""

    kind: Literal["cimd", "dcr"] = "dcr"

    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        if redirect_uri is None:
            return super().validate_redirect_uri(None)
        requested = str(redirect_uri)
        for registered in self.redirect_uris or []:
            if redirect_uri_matches(str(registered), requested):
                return redirect_uri
        raise InvalidRedirectUriError(f"Redirect URI '{requested}' not registered for client")


# ------------------------------------------------------------------ CIMD fetch


def is_public_ip(ip: str) -> bool:
    try:
        address = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_global and not address.is_multicast


async def resolve_host(host: str) -> list[str]:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ClientMetadataError(f"cannot resolve {host}") from exc
    return sorted({info[4][0] for info in infos})


def _check_metadata_url(url: str, allowed_hosts: list[str]) -> str:
    """Everything that can be refused before any network traffic. Returns the
    host."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise ClientMetadataError("client_id is not a valid URL") from exc
    if parts.scheme != "https" or not parts.hostname:
        raise ClientMetadataError("client metadata URL must be https")
    if port not in (None, 443):
        raise ClientMetadataError("client metadata URL must use port 443")
    if parts.username is not None or parts.password is not None:
        raise ClientMetadataError("client metadata URL must not carry credentials")
    if parts.path in ("", "/") or parts.query or parts.fragment:
        raise ClientMetadataError("client metadata URL needs a path and no query or fragment")
    if allowed_hosts and parts.hostname not in allowed_hosts:
        raise ClientMetadataError(f"client metadata host {parts.hostname} is not allowed")
    return parts.hostname


async def fetch_client_metadata(
    url: str,
    *,
    http: httpx.AsyncClient,
    resolve: Callable[[str], Awaitable[list[str]]],
    allowed_hosts: list[str],
) -> AveryClientInfo:
    host = _check_metadata_url(url, allowed_hosts)
    try:
        ipaddress.ip_address(host)
        addresses = [host]
    except ValueError:
        addresses = await resolve(host)
    if not addresses or not all(is_public_ip(a) for a in addresses):
        raise ClientMetadataError(f"client metadata host {host} is not a public address")

    try:
        async with http.stream(
            "GET", url, headers={"Accept": "application/json"}, follow_redirects=False
        ) as response:
            if response.status_code != 200:
                raise ClientMetadataError(f"client metadata URL answered {response.status_code}")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > CIMD_MAX_BYTES:
                    raise ClientMetadataError("client metadata document is too large")
    except httpx.HTTPError as exc:
        raise ClientMetadataError(f"cannot fetch client metadata: {type(exc).__name__}") from exc

    try:
        doc = json.loads(bytes(body))
    except ValueError as exc:
        raise ClientMetadataError("client metadata is not JSON") from exc
    return _client_from_document(url, doc)


def _client_from_document(url: str, doc: object) -> AveryClientInfo:
    if not isinstance(doc, dict):
        raise ClientMetadataError("client metadata is not a JSON object")
    if doc.get("client_id") != url:
        raise ClientMetadataError("client metadata client_id does not match its URL")
    name = doc.get("client_name")
    if not isinstance(name, str) or not name.strip():
        raise ClientMetadataError("client metadata has no client_name")
    uris = doc.get("redirect_uris")
    if not isinstance(uris, list) or not uris or not all(isinstance(u, str) for u in uris):
        raise ClientMetadataError("client metadata has no redirect_uris")
    if not all(redirect_uri_allowed(u) for u in uris):
        raise ClientMetadataError("client metadata has a redirect URI Avery does not allow")
    if doc.get("token_endpoint_auth_method") not in (None, "none"):
        raise ClientMetadataError("only public clients (token_endpoint_auth_method none) are supported")
    try:
        return AveryClientInfo(
            client_id=url,
            client_name=name.strip()[:200],
            redirect_uris=uris,
            token_endpoint_auth_method="none",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope=SCOPE,
            kind="cimd",
        )
    except ValueError as exc:
        raise ClientMetadataError("client metadata is malformed") from exc


_default_http: httpx.AsyncClient | None = None


async def default_fetch(url: str) -> AveryClientInfo:
    """The production fetch: one shared client, no redirects, 5 s timeout."""
    global _default_http
    if _default_http is None:
        _default_http = httpx.AsyncClient(follow_redirects=False, timeout=CIMD_TIMEOUT_SECONDS)
    return await fetch_client_metadata(
        url,
        http=_default_http,
        resolve=resolve_host,
        allowed_hosts=settings.mcp_client_metadata_host_list(),
    )


# ---------------------------------------------------------------- client store


def _dump(info: AveryClientInfo) -> str:
    return info.model_dump_json(exclude={"client_secret", "client_secret_expires_at"}, exclude_none=True)


class ClientStore:
    """Clients by id. `refetch_stale=False` (the token endpoint) never fetches:
    a refresh uses whatever copy was stored when the user connected, so it can
    never wait on, or fail because of, the client's website."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        fetch: Callable[[str], Awaitable[AveryClientInfo]],
        now: Callable[[], datetime] = datetime.now,
        refetch_stale: bool = True,
        fetch_deadline: float = CIMD_FETCH_DEADLINE_SECONDS,
    ) -> None:
        self._sessions = session_factory
        self._fetch = fetch
        self._now = now
        self._refetch_stale = refetch_stale
        self._deadline = fetch_deadline

    async def get_client(self, client_id: str) -> AveryClientInfo | None:
        # Read and close the session before any network I/O: a slow metadata
        # host must never pin a pooled database connection (anyone can make
        # this server fetch a URL of their choosing, unauthenticated).
        async with self._sessions() as session:
            row = await session.get(OAuthClient, client_id)
            kind = row.kind if row is not None else None
            info = row.client_info if row is not None else None
            fetched_at = row.fetched_at if row is not None else None
        if not client_id.startswith("https://"):
            if kind != "dcr":
                return None
            # The secret a DCR client was issued is never stored, so there is
            # nothing to check it against: present the client as public, and
            # the token endpoint ignores any secret it sends (as designed).
            return AveryClientInfo.model_validate_json(info).model_copy(
                update={"token_endpoint_auth_method": "none"}
            )

        allowed = settings.mcp_client_metadata_host_list()
        if allowed and urlsplit(client_id).hostname not in allowed:
            return None
        stored = AveryClientInfo.model_validate_json(info) if kind == "cimd" else None
        now = self._now()
        fresh = stored is not None and fetched_at is not None and now - fetched_at < CIMD_REFRESH_AFTER
        if fresh or (stored is not None and not self._refetch_stale):
            return stored
        if not self._refetch_stale:
            return None
        try:
            async with asyncio.timeout(self._deadline):
                fetched = await self._fetch(client_id)
        except (ClientMetadataError, TimeoutError):
            # A copy we validated before beats failing because the client's
            # website is slow or challenges our request.
            return stored
        async with self._sessions() as session:
            row = await session.get(OAuthClient, client_id)
            if row is None:
                row = OAuthClient(client_id=client_id, kind="cimd", created_at=now)
                session.add(row)
            row.kind = "cimd"
            row.client_info = _dump(fetched)
            row.fetched_at = now
            await session.commit()
        return fetched

    async def register(self, info: OAuthClientInformationFull) -> None:
        """DCR. The secret the SDK issued goes back to the client untouched but
        is never stored, so it is never checked (see the module docstring)."""
        if not info.client_name or not info.client_name.strip():
            raise RegistrationError(
                error="invalid_client_metadata", error_description="client_name is required"
            )
        for uri in info.redirect_uris or []:
            if not redirect_uri_allowed(str(uri)):
                raise RegistrationError(
                    error="invalid_redirect_uri",
                    error_description=f"redirect URI {uri} is not allowed",
                )
        stored = AveryClientInfo(
            **info.model_dump(exclude={"client_secret", "client_secret_expires_at"}),
            kind="dcr",
        )
        if stored.scope is None:
            stored.scope = SCOPE
        now = self._now()
        async with self._sessions() as session:
            await self._prune(session, now)
            session.add(
                OAuthClient(
                    client_id=stored.client_id, kind="dcr", client_info=_dump(stored), created_at=now
                )
            )
            await session.commit()

    async def _prune(self, session: AsyncSession, now: datetime) -> None:
        """Registration is open, so DCR clients that never got a grant are
        dropped after a day instead of accumulating forever."""
        granted = select(OAuthGrant.client_id)
        await session.execute(
            delete(OAuthClient).where(
                OAuthClient.kind == "dcr",
                OAuthClient.created_at < now - DCR_PRUNE_AFTER,
                OAuthClient.client_id.not_in(granted),
            )
        )
