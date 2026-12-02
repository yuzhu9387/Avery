"""The repeat revision upgrades, downgrades and re-upgrades cleanly, including over
tables the dev server's create_all already made.

Sync on purpose: alembic's env.py drives its own event loop with asyncio.run,
which cannot nest inside pytest-asyncio's running loop.
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import settings

BACKEND = Path(__file__).resolve().parent.parent
PREVIOUS = "c3d8a6f1e2b4"
OCCURRENCE_COLUMNS = {"repeat_rule_id", "repeat_index_date", "repeat_detached"}


def _config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def _shape(db_file: Path) -> tuple[set[str], set[str], set[str]]:
    engine = sa.create_engine(f"sqlite:///{db_file}")
    try:
        inspector = sa.inspect(engine)
        tables = set(inspector.get_table_names())
        task_cols = {c["name"] for c in inspector.get_columns("tasks")}
        event_cols = {c["name"] for c in inspector.get_columns("events")}
    finally:
        engine.dispose()
    return tables, task_cols, event_cols


def test_upgrade_adds_repeat_schema_and_downgrade_removes_it(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(_config(), "head")
    tables, task_cols, event_cols = _shape(db_file)
    assert {"repeat_rules", "repeat_skips"} <= tables
    assert OCCURRENCE_COLUMNS <= task_cols
    assert OCCURRENCE_COLUMNS <= event_cols

    command.downgrade(_config(), PREVIOUS)
    tables, task_cols, event_cols = _shape(db_file)
    assert not ({"repeat_rules", "repeat_skips"} & tables)
    assert not (OCCURRENCE_COLUMNS & task_cols)
    assert not (OCCURRENCE_COLUMNS & event_cols)

    command.upgrade(_config(), "head")
    tables, task_cols, _ = _shape(db_file)
    assert {"repeat_rules", "repeat_skips"} <= tables
    assert OCCURRENCE_COLUMNS <= task_cols


def test_upgrade_tolerates_precreated_tables(tmp_path, monkeypatch):
    """create_all on a hot-reloading dev server makes the new tables (never the new
    columns) before the migration runs."""
    db_file = tmp_path / "precreated.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")
    command.upgrade(_config(), PREVIOUS)

    import app.models  # noqa: F401
    from app.database import Base

    engine = sa.create_engine(f"sqlite:///{db_file}")
    try:
        Base.metadata.tables["repeat_rules"].create(engine)
        Base.metadata.tables["repeat_skips"].create(engine)
    finally:
        engine.dispose()

    command.upgrade(_config(), "head")
    tables, task_cols, event_cols = _shape(db_file)
    assert {"repeat_rules", "repeat_skips"} <= tables
    assert OCCURRENCE_COLUMNS <= task_cols
    assert OCCURRENCE_COLUMNS <= event_cols
