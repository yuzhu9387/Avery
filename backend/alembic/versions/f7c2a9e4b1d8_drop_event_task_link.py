"""drop events.task_id: tasks and events are fully separate

The user decided an event no longer records which to-do its time was spent on
(2026-12-02): a picker over every to-do did not scale, and the link added nothing
the two sides now need. Events are kept; only the link goes. A task's time spent
is its own planned slots.

Downgrade restores the column empty: the links themselves are not recoverable.

Revision ID: f7c2a9e4b1d8
Revises: e5b9d3a7c1f2
"""

import sqlalchemy as sa

from alembic import op

revision = "f7c2a9e4b1d8"
down_revision = "e5b9d3a7c1f2"
branch_labels = None
depends_on = None


def _columns() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("events")}


def upgrade() -> None:
    if "task_id" not in _columns():
        return
    op.drop_index("ix_events_task_id", table_name="events", if_exists=True)
    with op.batch_alter_table("events") as batch:
        batch.drop_column("task_id")


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.add_column(
            sa.Column(
                "task_id", sa.Integer(),
                sa.ForeignKey("tasks.id", name="fk_events_task_id", ondelete="CASCADE"),
                nullable=True,
            )
        )
    op.create_index("ix_events_task_id", "events", ["task_id"])
