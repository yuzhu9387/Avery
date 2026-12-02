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
TASK_COLUMNS = {"plan_id", "planned_time", "result"}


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
    finally:
        engine.dispose()
    return tables, task_columns, plan_columns


def test_upgrade_downgrade_upgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(_config(), "head")
    tables, task_columns, plan_columns = _inspect(db_file)
    assert PLAN_TABLES <= tables
    assert "plan_items" not in tables
    assert TASK_COLUMNS <= task_columns
    assert {"description", "goals", "day_notes"} <= plan_columns
    assert not ({"goal", "why"} & plan_columns)

    command.downgrade(_config(), "5c1e0a7b3d92")
    tables, task_columns, _ = _inspect(db_file)
    assert not (PLAN_TABLES & tables)
    assert not (TASK_COLUMNS & task_columns)

    command.upgrade(_config(), "head")
    tables, task_columns, _ = _inspect(db_file)
    assert PLAN_TABLES <= tables
    assert TASK_COLUMNS <= task_columns
