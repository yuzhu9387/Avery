"""task board: sort_order, custom_fields, updated_at, task_fields, task_view_settings

Revision ID: 7c4e9a1b3d52
Revises: 22d8b03f48f1
"""

import sqlalchemy as sa

from alembic import op

revision = "7c4e9a1b3d52"
down_revision = "22d8b03f48f1"
branch_labels = None
depends_on = None

# Number each user's tasks 1.0, 2.0, ... in creation order (id breaks ties). A
# correlated COUNT rather than a window function so it runs unchanged on SQLite
# and Postgres.
BACKFILL_SORT_ORDER_SQL = """
UPDATE tasks SET sort_order = (
    SELECT COUNT(*) FROM tasks AS earlier
    WHERE earlier.user_id = tasks.user_id
      AND (earlier.created_at < tasks.created_at
           OR (earlier.created_at = tasks.created_at AND earlier.id <= tasks.id))
)
"""

# A task was last touched when it was created or, if later, completed.
BACKFILL_UPDATED_AT_SQL = """
UPDATE tasks SET updated_at = CASE
    WHEN completed_at IS NOT NULL AND completed_at > created_at THEN completed_at
    ELSE created_at
END
"""


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(
            sa.Column("sort_order", sa.Float(), nullable=False, server_default="0")
        )
        batch.add_column(
            sa.Column("custom_fields", sa.JSON(), nullable=False, server_default="{}")
        )
        batch.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.current_timestamp(),
            )
        )

    op.create_table(
        "task_fields",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("sort_order", sa.Float(), nullable=False, server_default="0"),
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_task_fields_user_id", "task_fields", ["user_id"])

    op.create_table(
        "task_view_settings",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("settings", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )

    op.execute(BACKFILL_SORT_ORDER_SQL)
    op.execute(BACKFILL_UPDATED_AT_SQL)


def downgrade() -> None:
    op.drop_table("task_view_settings")
    op.drop_index("ix_task_fields_user_id", table_name="task_fields")
    op.drop_table("task_fields")
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("updated_at")
        batch.drop_column("custom_fields")
        batch.drop_column("sort_order")
