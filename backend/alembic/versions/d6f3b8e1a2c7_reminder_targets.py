"""reminders target an event or a task; offset and read state

A reminder used to belong to a to-do only. Tasks and events are now peers, so a
reminder targets exactly one of them:

- `task_id` becomes nullable and `event_id` is added (cascade on delete), with a
  CHECK that exactly one is set.
- `offset_minutes` makes a reminder relative: "this many minutes before the
  target's start". `remind_at` stays the stored fire time and is recomputed by the
  service when the target moves. NULL means an absolute reminder, which is what
  every existing row is.
- `read_at` backs the notification dropdown's unread state.

Existing rows are unchanged: they keep `task_id` and their absolute `remind_at`.

Downgrade: the old schema has no way to express an event reminder, so those rows
are DELETED (DROP_EVENT_REMINDERS_SQL). Task reminders round-trip; an offset one
keeps the fire time it last had and becomes an absolute one.

See docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md.

Revision ID: d6f3b8e1a2c7
Revises: c3d8a6f1e2b4
"""

import sqlalchemy as sa

from alembic import op

revision = "d6f3b8e1a2c7"
down_revision = "c3d8a6f1e2b4"
branch_labels = None
depends_on = None

CHECK_NAME = "ck_reminders_one_target"
FK_NAME = "fk_reminders_event_id_events"
INDEX_NAME = "ix_reminders_event_id"
# Exactly one target. A literal copy of the model's constraint on purpose: a
# revision must not import app code that can change after it ships.
ONE_TARGET_SQL = "(task_id IS NULL) <> (event_id IS NULL)"
DROP_EVENT_REMINDERS_SQL = "DELETE FROM reminders WHERE event_id IS NOT NULL"


def _inspector():
    return sa.inspect(op.get_bind())


def _columns() -> set[str]:
    return {c["name"] for c in _inspector().get_columns("reminders")}


def _checks() -> set[str]:
    return {c["name"] for c in _inspector().get_check_constraints("reminders") if c.get("name")}


def _foreign_keys() -> set[str]:
    return {fk["name"] for fk in _inspector().get_foreign_keys("reminders") if fk.get("name")}


def upgrade() -> None:
    if not _inspector().has_table("reminders"):
        return
    # The dev server's create_all may have built the table in its new shape already.
    existing = _columns()
    checks = _checks()
    with op.batch_alter_table("reminders") as batch:
        batch.alter_column("task_id", existing_type=sa.Integer(), nullable=True)
        if "event_id" not in existing:
            batch.add_column(sa.Column("event_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(FK_NAME, "events", ["event_id"], ["id"], ondelete="CASCADE")
        if "offset_minutes" not in existing:
            batch.add_column(sa.Column("offset_minutes", sa.Integer(), nullable=True))
        if "read_at" not in existing:
            batch.add_column(sa.Column("read_at", sa.DateTime(), nullable=True))
        if CHECK_NAME not in checks:
            batch.create_check_constraint(CHECK_NAME, sa.text(ONE_TARGET_SQL))
    op.create_index(INDEX_NAME, "reminders", ["event_id"], if_not_exists=True)


def downgrade() -> None:
    op.execute(DROP_EVENT_REMINDERS_SQL)
    op.drop_index(INDEX_NAME, table_name="reminders", if_exists=True)
    checks = _checks()
    fks = _foreign_keys()
    with op.batch_alter_table("reminders") as batch:
        if CHECK_NAME in checks:
            batch.drop_constraint(CHECK_NAME, type_="check")
        if FK_NAME in fks:
            batch.drop_constraint(FK_NAME, type_="foreignkey")
        batch.drop_column("read_at")
        batch.drop_column("offset_minutes")
        batch.drop_column("event_id")
        batch.alter_column("task_id", existing_type=sa.Integer(), nullable=False)
