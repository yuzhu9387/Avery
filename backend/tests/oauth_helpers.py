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
