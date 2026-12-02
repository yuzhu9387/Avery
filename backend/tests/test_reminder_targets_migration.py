"""The reminder-targets revision on a real migrated SQLite file: upgrade adds the
event target, offset and read state; downgrade round-trips task reminders.

Sync on purpose: alembic's env.py drives its own event loop with asyncio.run,
which cannot nest inside pytest-asyncio's running loop.
"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.config import settings

BACKEND = Path(__file__).resolve().parent.parent
REVISION = "d6f3b8e1a2c7"
PREVIOUS = "c3d8a6f1e2b4"


def _config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


@pytest.fixture
def db(tmp_path, monkeypatch):
    db_file = tmp_path / "migrate.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{db_file}")
    command.upgrade(_config(), "head")
    engine = sa.create_engine(f"sqlite:///{db_file}")
    yield engine
    engine.dispose()


def _seed_user_task_event(conn) -> tuple[int, int, int]:
    conn.execute(sa.text(
        "INSERT INTO users (id, email, name, password_hash, created_at) "
        "VALUES (1, 'a@example.com', 'A', 'x', '2026-12-01 00:00:00')"
    ))
    conn.execute(sa.text(
        "INSERT INTO tasks (id, user_id, name, tag_ids, notes, status, priority, created_at, "
        "sort_order, custom_fields, updated_at) VALUES (7, 1, 'Form', '[]', '', 'todo', 'normal', "
        "'2026-12-01 00:00:00', 0, '{}', '2026-12-01 00:00:00')"
    ))
    conn.execute(sa.text(
        "INSERT INTO events (id, user_id, title, start_at, end_at, tag_ids, source, "
        "routine_detached, all_day, notes) VALUES (9, 1, 'Meet', '2026-12-03 10:00:00', "
        "'2026-12-03 11:00:00', '[]', 'manual', 0, 0, '')"
    ))
    return 1, 7, 9


def _columns(engine, table: str) -> dict[str, dict]:
    return {c["name"]: c for c in sa.inspect(engine).get_columns(table)}


def test_single_head():
    # One head, and this revision is on its line (later revisions may follow it).
    script = ScriptDirectory.from_config(_config())
    heads = script.get_heads()
    assert len(heads) == 1
    assert REVISION in {r.revision for r in script.iterate_revisions(heads[0], "base")}


def test_upgrade_adds_targets_and_downgrade_round_trips_task_reminders(db, tmp_path):
    cols = _columns(db, "reminders")
    assert {"event_id", "offset_minutes", "read_at"} <= set(cols)
    assert cols["task_id"]["nullable"] is True
    assert "ix_reminders_event_id" in {i["name"] for i in sa.inspect(db).get_indexes("reminders")}

    with db.begin() as conn:
        _seed_user_task_event(conn)
        conn.execute(sa.text(
            "INSERT INTO reminders (id, user_id, task_id, remind_at, channel, offset_minutes) "
            "VALUES (1, 1, 7, '2026-12-03 08:45:00', 'inapp', 15)"
        ))
        conn.execute(sa.text(
            "INSERT INTO reminders (id, user_id, event_id, remind_at, channel) "
            "VALUES (2, 1, 9, '2026-12-03 09:45:00', 'inapp')"
        ))
    db.dispose()

    command.downgrade(_config(), PREVIOUS)
    cols = _columns(db, "reminders")
    assert not ({"event_id", "offset_minutes", "read_at"} & set(cols))
    assert cols["task_id"]["nullable"] is False
    with db.connect() as conn:
        rows = conn.execute(sa.text("SELECT id, task_id, remind_at FROM reminders")).all()
    # The event reminder has nowhere to live; the task reminder keeps its fire time
    # and simply becomes an absolute one.
    assert [(r.id, r.task_id) for r in rows] == [(1, 7)]
    assert str(rows[0].remind_at).startswith("2026-12-03 08:45:00")
    db.dispose()

    command.upgrade(_config(), "head")
    assert {"event_id", "offset_minutes", "read_at"} <= set(_columns(db, "reminders"))


def test_check_rejects_both_and_neither_target(db):
    with db.begin() as conn:
        _seed_user_task_event(conn)
    for values in ("1, 1, 7, 9", "2, 1, NULL, NULL"):
        with pytest.raises(sa.exc.IntegrityError):
            with db.begin() as conn:
                conn.execute(sa.text(
                    "INSERT INTO reminders (id, user_id, task_id, event_id, remind_at, channel) "
                    f"VALUES ({values}, '2026-12-03 09:00:00', 'inapp')"
                ))
