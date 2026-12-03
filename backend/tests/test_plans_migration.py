"""The plans revision upgrades and downgrades cleanly on a fresh database.

Sync on purpose: alembic's env.py drives its own event loop with asyncio.run,
which cannot nest inside pytest-asyncio's running loop.
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import settings

BACKEND = Path(__file__).resolve().parent.parent
PLAN_TABLES = {"plans", "plan_checkins"}
TASK_COLUMNS = {"plan_id"}
# Columns of earlier drafts of this revision that the simplified plan does without.
GONE_TASK_COLUMNS = {"plan_time", "result"}
GONE_PLAN_COLUMNS = {"goal", "why", "day_notes", "default_start_time", "default_minutes"}


def _config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def _inspect(db_file: Path) -> tuple[set[str], set[str], set[str]]:
    engine = sa.create_engine(f"sqlite:///{db_file}")
    try:
        inspector = sa.inspect(engine)
        tables = set(inspector.get_table_names())
        task_columns = {c["name"] for c in inspector.get_columns("tasks")}
        plan_columns = (
            {c["name"] for c in inspector.get_columns("plans")} if "plans" in tables else set()
        )
        checkin_columns = (
            {c["name"]: c for c in inspector.get_columns("plan_checkins")}
            if "plan_checkins" in tables
            else {}
        )
    finally:
        engine.dispose()
    return tables, task_columns, plan_columns, checkin_columns


def test_upgrade_downgrade_upgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(_config(), "head")
    tables, task_columns, plan_columns, checkin_columns = _inspect(db_file)
    assert PLAN_TABLES <= tables
    assert "plan_items" not in tables
    assert TASK_COLUMNS <= task_columns
    assert not (GONE_TASK_COLUMNS & task_columns)
    assert {"description", "goals", "criteria", "phases"} <= plan_columns
    assert not (GONE_PLAN_COLUMNS & plan_columns)
    # Log entries and weekly reviews share the table; only a review has a decision.
    assert checkin_columns["kind"]["nullable"] is False
    assert checkin_columns["decision"]["nullable"] is True

    command.downgrade(_config(), "f7c2a9e4b1d8")
    tables, task_columns, _, _ = _inspect(db_file)
    assert not (PLAN_TABLES & tables)
    assert not (TASK_COLUMNS & task_columns)

    command.upgrade(_config(), "head")
    tables, task_columns, _, checkin_columns = _inspect(db_file)
    assert PLAN_TABLES <= tables
    assert TASK_COLUMNS <= task_columns
    assert "kind" in checkin_columns
