from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ClientDescription(BaseModel):
    """Who is asking, as the consent page and the Account page show it."""

    client_name: str
    # "published": the name comes from a metadata document on `publisher_host`
    # (CIMD). "self_declared": the app registered itself and named itself (DCR).
    identity: Literal["published", "self_declared"]
    publisher_host: str | None
    # Where codes are sent: a web host, or None for an app on the user's device.
    redirect_host: str | None


class ConnectRequestOut(ClientDescription):
    expires_at: datetime


class RedirectOut(BaseModel):
    redirect_url: str


class GrantOut(ClientDescription):
    id: int
    created_at: datetime
    last_used_at: datetime | None


class McpInfoOut(BaseModel):
    """Where MCP clients connect, or None when the remote server is off."""

    mcp_url: str | None
