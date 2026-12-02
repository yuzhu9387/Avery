"""tasks and events are peers: convert task cards, drop events.kind

A task card (an event with kind="task") was how a to-do reached the calendar, and
its title, notes and done state were read from its task. Tasks now carry their own
planned date and time (a1c4e7d2b9f0), so cards are converted and the column goes:

- A past card is logged time. It becomes a plain event linked to its task
  (task_id kept), titled with the task's name and carrying the task's finish
  stamp — the done state it showed until now. Its minutes stay in every ratio.
- The earliest upcoming card of a task gives the task its planned date and time
  (and est_minutes from its length, if the task had none) and is removed.
- Further upcoming cards become linked plain events, like past ones.
- A task whose cards are all past is planned on the latest card's day, without a
  time, so an unfinished one surfaces as overdue instead of vanishing.
- A task that already has a planned date keeps it; all its cards become events.

SQLAlchemy Core rather than raw SQL, so the date and time taken from start_at are
computed identically on SQLite and Postgres (as in 22d8b03f48f1). The functions are
exposed for tests/test_peers_migration.py.

See docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md.

Revision ID: b7e2f4a9c1d3
Revises: a1c4e7d2b9f0
"""

import logging
from collections import defaultdict
from datetime import datetime, time, timedelta

import sqlalchemy as sa

from alembic import op

revision = "b7e2f4a9c1d3"
down_revision = "a1c4e7d2b9f0"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

DEFAULT_MINUTES = 30
DOWNGRADE_CARD_TIME = time(9, 0)
# A card recreated by the downgrade carries one of these in its notes (a card's own
# notes are never shown — the old code reads them from its task), so a later upgrade
# folds it back into the task's plan instead of converting it into logged time. The
# suffix records whether the task had a time, which the card's 09:00 would hide.
RESTORED_TIMED = "[avery:restored-card:timed]"
RESTORED_UNTIMED = "[avery:restored-card:untimed]"

_events = sa.table(
    "events",
    sa.column("id", sa.Integer),
    sa.column("user_id", sa.Integer),
    sa.column("task_id", sa.Integer),
    sa.column("title", sa.String),
    sa.column("start_at", sa.DateTime),
    sa.column("end_at", sa.DateTime),
    sa.column("tag_ids", sa.JSON),
    sa.column("source", sa.String),
    sa.column("kind", sa.String),
    sa.column("completed_at", sa.DateTime),
    sa.column("routine_detached", sa.Boolean),
    sa.column("all_day", sa.Boolean),
    sa.column("notes", sa.Text),
)
_tasks = sa.table(
    "tasks",
    sa.column("id", sa.Integer),
    sa.column("user_id", sa.Integer),
    sa.column("name", sa.String),
    sa.column("tag_ids", sa.JSON),
    sa.column("est_minutes", sa.Integer),
    sa.column("completed_at", sa.DateTime),
    sa.column("planned_date", sa.Date),
    sa.column("planned_time", sa.Time),
)


def _as_datetime(value) -> datetime:
    # SQLite hands back strings through a bare sa.table(); Postgres hands back datetimes.
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _absorb_restored_cards(connection) -> None:
    """Undo restore_cards: give each task back the plan its restored card stood for
    (unless the task still has one) and drop the card. Never logged time."""
    restored = connection.execute(
        sa.select(_events.c.id, _events.c.task_id, _events.c.start_at, _events.c.notes)
        .where(_events.c.kind == "task", _events.c.notes.in_([RESTORED_TIMED, RESTORED_UNTIMED]))
    ).all()
    for card in restored:
        task = connection.execute(
            sa.select(_tasks.c.planned_date).where(_tasks.c.id == card.task_id)
        ).first()
        if task is not None and task.planned_date is None:
            start = _as_datetime(card.start_at)
            connection.execute(
                _tasks.update().where(_tasks.c.id == card.task_id).values(
                    planned_date=start.date(),
                    planned_time=start.time() if card.notes == RESTORED_TIMED else None,
                )
            )
        connection.execute(_events.delete().where(_events.c.id == card.id))


def convert_cards(connection, now: datetime) -> int:
    """Convert every task card. Returns how many tasks had more than one card."""
    _absorb_restored_cards(connection)
    cards = connection.execute(
        sa.select(_events.c.id, _events.c.task_id, _events.c.start_at, _events.c.end_at)
        .where(_events.c.kind == "task", _events.c.task_id.is_not(None))
        .order_by(_events.c.start_at, _events.c.id)
    ).all()
    by_task: dict[int, list] = defaultdict(list)
    for card in cards:
        by_task[card.task_id].append(card)

    tasks = {
        t.id: t
        for t in connection.execute(
            sa.select(
                _tasks.c.id, _tasks.c.name, _tasks.c.est_minutes,
                _tasks.c.completed_at, _tasks.c.planned_date,
            ).where(_tasks.c.id.in_(list(by_task)))
        ).all()
    }

    for task_id, task_cards in by_task.items():
        task = tasks.get(task_id)
        if task is None:  # FK cascade makes this impossible; never crash a deploy on it
            continue
        to_plain = list(task_cards)
        if task.planned_date is None:
            upcoming = [c for c in task_cards if _as_datetime(c.start_at) >= now]
            if upcoming:
                first = upcoming[0]
                start = _as_datetime(first.start_at)
                minutes = int((_as_datetime(first.end_at) - start).total_seconds() // 60)
                connection.execute(
                    _tasks.update().where(_tasks.c.id == task_id).values(
                        planned_date=start.date(),
                        planned_time=start.time(),
                        est_minutes=task.est_minutes if task.est_minutes is not None else minutes,
                    )
                )
                connection.execute(_events.delete().where(_events.c.id == first.id))
                to_plain.remove(first)
            else:
                latest = max(_as_datetime(c.start_at) for c in task_cards)
                connection.execute(
                    _tasks.update().where(_tasks.c.id == task_id).values(planned_date=latest.date())
                )
        if to_plain:
            connection.execute(
                _events.update()
                .where(_events.c.id.in_([c.id for c in to_plain]))
                .values(kind="event", title=task.name, completed_at=task.completed_at)
            )

    multi = sum(1 for cs in by_task.values() if len(cs) > 1)
    logger.info("peers migration: %d task card(s), %d task(s) had several", len(cards), multi)
    return multi


def restore_cards(connection) -> None:
    """Downgrade: one card per task with a planned date (09:00 when untimed)."""
    rows = connection.execute(
        sa.select(
            _tasks.c.id, _tasks.c.user_id, _tasks.c.tag_ids, _tasks.c.est_minutes,
            _tasks.c.planned_date, _tasks.c.planned_time,
        ).where(_tasks.c.planned_date.is_not(None))
    ).all()
    for t in rows:
        planned_date = t.planned_date
        if not hasattr(planned_date, "year"):
            planned_date = datetime.fromisoformat(str(planned_date)).date()
        planned_time = t.planned_time
        if planned_time is not None and not isinstance(planned_time, time):
            planned_time = time.fromisoformat(str(planned_time))
        start = datetime.combine(planned_date, planned_time or DOWNGRADE_CARD_TIME)
        tag_ids = t.tag_ids if not isinstance(t.tag_ids, str) else __import__("json").loads(t.tag_ids)
        connection.execute(
            _events.insert().values(
                user_id=t.user_id, task_id=t.id, title="", kind="task",
                notes=RESTORED_TIMED if planned_time is not None else RESTORED_UNTIMED,
                source="manual", start_at=start,
                end_at=start + timedelta(minutes=t.est_minutes or DEFAULT_MINUTES),
                tag_ids=tag_ids, completed_at=None, routine_detached=False, all_day=False,
            )
        )


def _has_kind() -> bool:
    return "kind" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}


def upgrade() -> None:
    if not _has_kind():
        return
    convert_cards(op.get_bind(), datetime.now())
    with op.batch_alter_table("events") as batch:
        batch.drop_column("kind")


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.add_column(
            sa.Column("kind", sa.String(length=8), nullable=False, server_default="event")
        )
    restore_cards(op.get_bind())
