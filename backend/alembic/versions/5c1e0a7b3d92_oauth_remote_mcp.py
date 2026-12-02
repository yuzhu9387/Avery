"""oauth for the remote MCP server

Avery becomes an OAuth authorization server so any MCP client can connect to
/mcp after the user approves it (see
docs/superpowers/specs/2026-12-01-remote-mcp-connector-design.md):

- oauth_clients: clients identified by a metadata document (CIMD) or
  registered dynamically (DCR). Never a client secret.
- oauth_authorization_requests: one row per /oauth/authorize, carrying the
  pending consent and then the hashed one-time code.
- oauth_grants: one user's approval of one client; holds the hashed refresh
  token.
- agent_tokens.oauth_grant_id / expires_at: an OAuth access token is an agent
  token row that belongs to a grant and expires after an hour. Hand-made
  tokens leave both NULL.

Revision ID: 5c1e0a7b3d92
Revises: 7c4e9a1b3d52
"""

import sqlalchemy as sa

from alembic import op

revision = "5c1e0a7b3d92"
down_revision = "7c4e9a1b3d52"
branch_labels = None
depends_on = None


def _create_tables() -> None:
    op.create_table(
        "oauth_clients",
        sa.Column("client_id", sa.String(length=512), primary_key=True),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("client_info", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "oauth_authorization_requests",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("client_id", sa.String(length=512), nullable=False),
        sa.Column("client_name", sa.String(length=200), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("redirect_uri_provided_explicitly", sa.Boolean(), nullable=False),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("code_challenge", sa.String(length=128), nullable=False),
        sa.Column("scopes", sa.String(length=200), nullable=False),
        sa.Column("resource", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=True, unique=True),
        sa.Column("code_expires_at", sa.DateTime(), nullable=True),
        sa.Column("used_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "oauth_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("client_id", sa.String(length=512), nullable=False),
        sa.Column("client_name", sa.String(length=200), nullable=False),
        sa.Column("client_kind", sa.String(length=8), nullable=False),
        sa.Column("redirect_host", sa.String(length=255), nullable=True),
        sa.Column("scopes", sa.String(length=200), nullable=False),
        sa.Column("resource", sa.String(length=512), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("refresh_salt", sa.String(length=64), nullable=False),
        sa.Column("prev_refresh_token_hash", sa.String(length=64), nullable=True),
        sa.Column("refresh_rotated_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_oauth_grants_user_id", "oauth_grants", ["user_id"])
    op.create_index(
        "ix_oauth_grants_prev_refresh_token_hash", "oauth_grants", ["prev_refresh_token_hash"]
    )


def upgrade() -> None:
    # A local dev server runs Base.metadata.create_all at startup, so a dev
    # SQLite database can already hold these tables before this runs (see
    # 22d8b03f48f1). create_all never adds columns, so the agent_tokens columns
    # below are always ours to add. In production the guard is a no-op.
    if not sa.inspect(op.get_bind()).has_table("oauth_grants"):
        _create_tables()
    with op.batch_alter_table("agent_tokens") as batch:
        batch.add_column(sa.Column("oauth_grant_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("expires_at", sa.DateTime(), nullable=True))
        batch.create_foreign_key(
            "fk_agent_tokens_oauth_grant_id",
            "oauth_grants",
            ["oauth_grant_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("ix_agent_tokens_oauth_grant_id", ["oauth_grant_id"])


def downgrade() -> None:
    with op.batch_alter_table("agent_tokens") as batch:
        batch.drop_index("ix_agent_tokens_oauth_grant_id")
        batch.drop_constraint("fk_agent_tokens_oauth_grant_id", type_="foreignkey")
        batch.drop_column("expires_at")
        batch.drop_column("oauth_grant_id")
    op.drop_index("ix_oauth_grants_prev_refresh_token_hash", table_name="oauth_grants")
    op.drop_index("ix_oauth_grants_user_id", table_name="oauth_grants")
    op.drop_table("oauth_grants")
    op.drop_table("oauth_authorization_requests")
    op.drop_table("oauth_clients")
