"""task planned date and time

A task gets its own place on the calendar: the day it is planned for and,
optionally, the time it starts. Until now a task reached the calendar only by
borrowing an event (a kind="task" card). See
docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md.

Revision ID: a1c4e7d2b9f0
Revises: 22d8b03f48f1
"""

import sqlalchemy as sa

from alembic import op

revision = "a1c4e7d2b9f0"
down_revision = "22d8b03f48f1"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # The dev server's create_all may have created these already.
    existing = _columns("tasks")
    with op.batch_alter_table("tasks") as batch:
        if "planned_date" not in existing:
            batch.add_column(sa.Column("planned_date", sa.Date(), nullable=True))
        if "planned_time" not in existing:
            batch.add_column(sa.Column("planned_time", sa.Time(), nullable=True))
    op.create_index("ix_tasks_planned_date", "tasks", ["planned_date"], if_not_exists=True)


def downgrade() -> None:
    op.drop_index("ix_tasks_planned_date", table_name="tasks", if_exists=True)
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("planned_time")
        batch.drop_column("planned_date")
