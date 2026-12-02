"""plans, plan_checkins, and the plan columns on tasks

A plan's sessions are ordinary tasks: `tasks.plan_id` links one to its plan,
`plan_time` is the time a session has before it is on the calendar (the task's
own planned time needs a planned date, a1c4e7d2b9f0), and `result` is what
happened. Goals, criteria, phases and day notes are small JSON lists on the plan.

Revision ID: a7d3e9c15b24
Revises: e5b9d3a7c1f2
"""

import sqlalchemy as sa

from alembic import op

revision = "a7d3e9c15b24"
down_revision = "e5b9d3a7c1f2"
branch_labels = None
depends_on = None


def _create_tables() -> None:
    op.create_table(
        "plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("outcome", sa.String(16), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("closed_on", sa.Date(), nullable=True),
        sa.Column("tag_ids", sa.JSON(), nullable=False),
        sa.Column("default_start_time", sa.Time(), nullable=True),
        sa.Column("default_minutes", sa.Integer(), nullable=True),
        sa.Column("goals", sa.JSON(), nullable=False),
        sa.Column("criteria", sa.JSON(), nullable=False),
        sa.Column("phases", sa.JSON(), nullable=False),
        sa.Column("day_notes", sa.JSON(), nullable=False),
        sa.Column("retro", sa.Text(), nullable=False, server_default=""),
        sa.Column("final", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_plans_user_id", "plans", ["user_id"])

    op.create_table(
        "plan_checkins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "plan_id",
            sa.Integer(),
            sa.ForeignKey("plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_plan_checkins_plan_id", "plan_checkins", ["plan_id"])


def upgrade() -> None:
    # A local dev server runs Base.metadata.create_all at startup, so a dev
    # SQLite database can already hold the plan tables before this runs (see
    # 22d8b03f48f1). create_all never adds columns, so the task columns below
    # are always ours to add. In production the guard is a no-op.
    if not sa.inspect(op.get_bind()).has_table("plans"):
        _create_tables()
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("plan_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("plan_time", sa.Time(), nullable=True))
        batch.add_column(sa.Column("result", sa.Text(), nullable=False, server_default=""))
        batch.create_foreign_key(
            "fk_tasks_plan_id", "plans", ["plan_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_index("ix_tasks_plan_id", ["plan_id"])


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_index("ix_tasks_plan_id")
        batch.drop_constraint("fk_tasks_plan_id", type_="foreignkey")
        batch.drop_column("result")
        batch.drop_column("plan_time")
        batch.drop_column("plan_id")
    op.drop_index("ix_plan_checkins_plan_id", table_name="plan_checkins")
    op.drop_table("plan_checkins")
    op.drop_index("ix_plans_user_id", table_name="plans")
    op.drop_table("plans")
