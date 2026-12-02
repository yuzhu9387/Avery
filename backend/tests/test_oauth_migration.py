"""The remote-MCP revision upgrades and downgrades cleanly on a fresh database.

Sync on purpose: alembic's env.py drives its own event loop with asyncio.run,
which cannot nest inside pytest-asyncio's running loop.
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import settings

BACKEND = Path(__file__).resolve().parent.parent
NEW_TABLES = {"oauth_clients", "oauth_authorization_requests", "oauth_grants"}


def _config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def _inspect(db_file: Path) -> tuple[set[str], set[str]]:
    engine = sa.create_engine(f"sqlite:///{db_file}")
    try:
        inspector = sa.inspect(engine)
        tables = set(inspector.get_table_names())
        columns = {c["name"] for c in inspector.get_columns("agent_tokens")}
    finally:
        engine.dispose()
    return tables, columns


def test_upgrade_creates_oauth_tables_and_downgrade_removes_them(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(_config(), "head")
    tables, columns = _inspect(db_file)
    assert NEW_TABLES <= tables
    assert {"oauth_grant_id", "expires_at"} <= columns

    command.downgrade(_config(), "22d8b03f48f1")
    tables, columns = _inspect(db_file)
    assert not (NEW_TABLES & tables)
    assert not ({"oauth_grant_id", "expires_at"} & columns)
