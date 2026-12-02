"""drop tasks.is_floating

"Floating" was a checkbox for something the data already says: a task with no
planned date is unscheduled. The Tasks page now derives that list.

Revision ID: c3d8a6f1e2b4
Revises: b7e2f4a9c1d3
"""

import sqlalchemy as sa

from alembic import op

revision = "c3d8a6f1e2b4"
down_revision = "b7e2f4a9c1d3"
branch_labels = None
depends_on = None

RESTORE_FLOATING_SQL = "UPDATE tasks SET is_floating = (planned_date IS NULL)"


def upgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("tasks")}
    if "is_floating" not in columns:
        return
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("is_floating")


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(
            sa.Column("is_floating", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    op.execute(RESTORE_FLOATING_SQL)
