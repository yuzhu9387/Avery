"""State for Avery's OAuth authorization server (the remote MCP endpoint).

Everything lives in the database, never in process memory: Cloud Run runs
several instances and restarts freely, and a token request may land on a
different instance from the authorization that preceded it. See
docs/superpowers/specs/2026-12-01-remote-mcp-connector-design.md.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class OAuthClient(Base):
    """A client we have identified: fetched from its metadata document (CIMD,
    `client_id` is that URL) or registered dynamically (DCR).

    `client_info` is the SDK's client model as JSON and never holds a client
    secret: PKCE and the exact redirect URI protect the flow, and a stored
    plaintext secret would only be something to leak.
    """

    __tablename__ = "oauth_clients"

    client_id: Mapped[str] = mapped_column(String(512), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # "cimd" | "dcr"
    client_info: Mapped[str] = mapped_column(Text, nullable=False)
    # CIMD only: when the document was last fetched successfully.
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class OAuthAuthorizationRequest(Base):
    """One /oauth/authorize request, from "pending consent" to "code used".

    The random `id` is what the consent page URL carries. Approving fills in
    `user_id` and the one-time code (stored hashed); exchanging the code sets
    `used_at`.
    """

    __tablename__ = "oauth_authorization_requests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(512), nullable=False)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(Text, nullable=False)
    redirect_uri_provided_explicitly: Mapped[bool] = mapped_column(Boolean, nullable=False)
    state: Mapped[str | None] = mapped_column(Text, nullable=True)
    code_challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    scopes: Mapped[str] = mapped_column(String(200), nullable=False)
    resource: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    code_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OAuthGrant(Base):
    """One user's approval of one client. Owns the refresh token; its access
    tokens are `agent_tokens` rows pointing back here."""

    __tablename__ = "oauth_grants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[str] = mapped_column(String(512), nullable=False)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False)
    client_kind: Mapped[str] = mapped_column(String(8), nullable=False)  # "cimd" | "dcr"
    # The web host the client's redirect goes to; NULL for an app on the
    # user's device (loopback or a private-use scheme).
    redirect_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    scopes: Mapped[str] = mapped_column(String(200), nullable=False)
    resource: Mapped[str] = mapped_column(String(512), nullable=False)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # Per-grant secret: each refresh token is HMAC(salt, previous token), so a
    # retried or concurrent refresh gets the same successor, and a stolen
    # token alone cannot predict the next one.
    refresh_salt: Mapped[str] = mapped_column(String(64), nullable=False)
    prev_refresh_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    refresh_rotated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
