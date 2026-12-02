"""The card conversion in the peers migration, run against a schema at the previous
head (events still carry `kind`). A plain sync SQLite engine, because the app's own
test schema no longer has the column the conversion reads."""

import importlib.util
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa

NOW = datetime(2026, 12, 2, 12, 0)

SCHEMA = [
    """CREATE TABLE tasks (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name VARCHAR(200) NOT NULL,
       tag_ids JSON NOT NULL DEFAULT '[]', notes TEXT NOT NULL DEFAULT '', status VARCHAR(16) NOT NULL DEFAULT 'todo',
       est_minutes INTEGER, completed_at DATETIME, planned_date DATE, planned_time TIME)""",
    """CREATE TABLE events (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, task_id INTEGER,
       title VARCHAR(200) NOT NULL DEFAULT '', start_at DATETIME NOT NULL, end_at DATETIME NOT NULL,
       tag_ids JSON NOT NULL DEFAULT '[]', source VARCHAR(16) NOT NULL DEFAULT 'manual',
       kind VARCHAR(8) NOT NULL DEFAULT 'event', completed_at DATETIME, routine_block_id INTEGER,
       routine_detached BOOLEAN NOT NULL DEFAULT 0, external_id VARCHAR(128),
       all_day BOOLEAN NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '')""",
]


def _migration():
    path = next(Path(__file__).parents[1].glob("alembic/versions/*_events_tasks_peers.py"))
    spec = importlib.util.spec_from_file_location("peers_migration", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def conn(tmp_path):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    with engine.begin() as c:
        for ddl in SCHEMA:
            c.execute(sa.text(ddl))
        yield c
    engine.dispose()


def _iso(values: dict) -> dict:
    # Raw text binds: store dates and times in the ISO form SQLAlchemy's own types
    # write (sqlite3's default datetime adapter is deprecated).
    return {
        k: v.isoformat(sep=" ") if isinstance(v, datetime)
        else v.isoformat() if isinstance(v, (date, time)) else v
        for k, v in values.items()
    }


def _task(conn, tid, name, **kw):
    cols = _iso({"id": tid, "user_id": 1, "name": name, **kw})
    conn.execute(
        sa.text(f"INSERT INTO tasks ({', '.join(cols)}) VALUES ({', '.join(':' + k for k in cols)})"),
        cols,
    )


def _card(conn, eid, tid, start, minutes=60, **kw):
    cols = {"id": eid, "user_id": 1, "task_id": tid, "kind": "task", "title": "", "notes": "",
            "start_at": start, "end_at": start + timedelta(minutes=minutes),
            "tag_ids": "[3]", **kw}
    cols = _iso(cols)
    conn.execute(
        sa.text(f"INSERT INTO events ({', '.join(cols)}) VALUES ({', '.join(':' + k for k in cols)})"),
        cols,
    )


def _event(conn, eid):
    return conn.execute(sa.text("SELECT * FROM events WHERE id = :i"), {"i": eid}).mappings().first()


def _taskrow(conn, tid):
    return conn.execute(sa.text("SELECT * FROM tasks WHERE id = :i"), {"i": tid}).mappings().first()


def test_past_cards_become_linked_plain_events(conn):
    _task(conn, 1, "Run", status="done", completed_at=datetime(2026, 11, 30, 10))
    _card(conn, 10, 1, datetime(2026, 11, 30, 9))
    _migration().convert_cards(conn, NOW)
    row = _event(conn, 10)
    assert row["kind"] == "event"
    assert row["title"] == "Run"
    assert row["task_id"] == 1
    assert row["tag_ids"] == "[3]"
    assert str(row["start_at"]).startswith("2026-11-30 09:00")
    assert str(row["completed_at"]).startswith("2026-11-30 10:00")


def test_earliest_upcoming_card_plans_the_task_and_is_removed(conn):
    _task(conn, 1, "Form")
    _task(conn, 2, "Sized", est_minutes=45)
    _card(conn, 10, 1, datetime(2026, 12, 3, 14, 30), minutes=90)
    _card(conn, 20, 2, datetime(2026, 12, 4, 8), minutes=60)
    _migration().convert_cards(conn, NOW)
    t1, t2 = _taskrow(conn, 1), _taskrow(conn, 2)
    assert str(t1["planned_date"]) == "2026-12-03"
    assert str(t1["planned_time"]).startswith("14:30")
    assert t1["est_minutes"] == 90
    assert t2["est_minutes"] == 45  # an existing estimate is kept
    assert _event(conn, 10) is None and _event(conn, 20) is None


def test_further_upcoming_cards_become_linked_events(conn):
    _task(conn, 1, "Study")
    _card(conn, 10, 1, datetime(2026, 12, 3, 9))
    _card(conn, 11, 1, datetime(2026, 12, 5, 9))
    _migration().convert_cards(conn, NOW)
    assert _event(conn, 10) is None
    later = _event(conn, 11)
    assert (later["kind"], later["title"], later["task_id"]) == ("event", "Study", 1)


def test_task_with_only_past_cards_is_planned_on_the_latest_card_day_without_time(conn):
    _task(conn, 1, "Old")
    _card(conn, 10, 1, datetime(2026, 11, 20, 9))
    _card(conn, 11, 1, datetime(2026, 11, 25, 9))
    _migration().convert_cards(conn, NOW)
    t = _taskrow(conn, 1)
    assert str(t["planned_date"]) == "2026-11-25"
    assert t["planned_time"] is None
    assert _event(conn, 10)["kind"] == "event" and _event(conn, 11)["kind"] == "event"


def test_archived_task_card_keeps_archive_and_minutes(conn):
    _task(conn, 1, "Gone", status="archived", completed_at=datetime(2026, 11, 1, 8))
    _card(conn, 10, 1, datetime(2026, 11, 1, 7))
    _migration().convert_cards(conn, NOW)
    assert _taskrow(conn, 1)["status"] == "archived"
    row = _event(conn, 10)
    assert row["kind"] == "event" and row["task_id"] == 1
    assert str(row["completed_at"]).startswith("2026-11-01 08:00")


def test_task_already_planned_keeps_its_plan_and_cards_become_events(conn):
    _task(conn, 1, "Planned", planned_date=date(2026, 12, 10), planned_time=time(7))
    _card(conn, 10, 1, datetime(2026, 12, 3, 9))
    _migration().convert_cards(conn, NOW)
    assert str(_taskrow(conn, 1)["planned_date"]) == "2026-12-10"
    assert _event(conn, 10)["kind"] == "event"


def test_convert_reports_tasks_with_several_cards(conn):
    _task(conn, 1, "A")
    _task(conn, 2, "B")
    _card(conn, 10, 1, datetime(2026, 12, 3, 9))
    _card(conn, 11, 1, datetime(2026, 12, 4, 9))
    _card(conn, 20, 2, datetime(2026, 12, 3, 9))
    assert _migration().convert_cards(conn, NOW) == 1


def test_downgrade_recreates_one_card_per_planned_task(conn):
    _task(conn, 1, "Timed", planned_date=date(2026, 12, 3), planned_time=time(14), est_minutes=90,
          tag_ids="[5]")
    _task(conn, 2, "Day only", planned_date=date(2026, 12, 4))
    _task(conn, 3, "Loose")
    _migration().restore_cards(conn)
    cards = conn.execute(
        sa.text("SELECT task_id, start_at, end_at, kind, tag_ids FROM events ORDER BY task_id")
    ).mappings().all()
    assert [c["task_id"] for c in cards] == [1, 2]
    assert all(c["kind"] == "task" for c in cards)
    assert str(cards[0]["start_at"]).startswith("2026-12-03 14:00")
    assert str(cards[0]["end_at"]).startswith("2026-12-03 15:30")
    assert cards[0]["tag_ids"] == "[5]"
    assert str(cards[1]["start_at"]).startswith("2026-12-04 09:00")
    assert str(cards[1]["end_at"]).startswith("2026-12-04 09:30")


def test_downgrade_then_upgrade_round_trips_without_inventing_time(conn):
    """A full downgrade (planned columns dropped) then upgrade must give back the same
    tasks and no events: restored cards are recognised and absorbed, not logged."""
    mod = _migration()
    _task(conn, 1, "Past timed", planned_date=date(2026, 11, 20), planned_time=time(14), est_minutes=45)
    _task(conn, 2, "Future untimed", planned_date=date(2026, 12, 10))
    _task(conn, 3, "Loose")
    mod.restore_cards(conn)
    # The rest of the downgrade (a1c4e7d2b9f0) drops the planned columns.
    conn.execute(sa.text("UPDATE tasks SET planned_date = NULL, planned_time = NULL"))
    mod.convert_cards(conn, NOW)
    assert conn.execute(sa.text("SELECT count(*) FROM events")).scalar() == 0
    t1, t2, t3 = _taskrow(conn, 1), _taskrow(conn, 2), _taskrow(conn, 3)
    assert (str(t1["planned_date"]), str(t1["planned_time"])[:5], t1["est_minutes"]) == ("2026-11-20", "14:00", 45)
    assert (str(t2["planned_date"]), t2["planned_time"], t2["est_minutes"]) == ("2026-12-10", None, None)
    assert t3["planned_date"] is None


def test_one_step_downgrade_then_upgrade_keeps_planned_fields(conn):
    mod = _migration()
    _task(conn, 1, "Timed", planned_date=date(2026, 12, 3), planned_time=time(9, 30), est_minutes=20)
    mod.restore_cards(conn)
    mod.convert_cards(conn, NOW)
    assert conn.execute(sa.text("SELECT count(*) FROM events")).scalar() == 0
    t = _taskrow(conn, 1)
    assert (str(t["planned_date"]), str(t["planned_time"])[:5], t["est_minutes"]) == ("2026-12-03", "09:30", 20)
