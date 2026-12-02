"""repeat rules, skips, and occurrence columns on tasks and events

Events (manual/agent) and tasks can repeat. Each occurrence is a real row carrying
the rule that produced it and the date it was produced for; `repeat_detached`
marks one edited on its own. `repeat_skips` records deleted event occurrences so
they are not generated again. See
docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md ("Repeat").

Revision ID: e5b9d3a7c1f2
Revises: d6f3b8e1a2c7
"""

import sqlalchemy as sa

from alembic import op

revision = "e5b9d3a7c1f2"
down_revision = "d6f3b8e1a2c7"
branch_labels = None
depends_on = None

OCCURRENCE_TABLES = ("tasks", "events")


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # The dev server's create_all may already have made the two new tables (with
    # their indexes) the moment the models existed; it never adds columns, so the
    # occurrence columns below are always ours to add. Production runs
    # `alembic upgrade head` first, where these guards are no-ops.
    if not _has_table("repeat_rules"):
        op.create_table(
            "repeat_rules",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("kind", sa.String(8), nullable=False),
            sa.Column("freq", sa.String(8), nullable=False),
            sa.Column("interval", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("weekdays", sa.JSON(), nullable=False),
            sa.Column("month_day", sa.Integer(), nullable=True),
            sa.Column("starts_on", sa.Date(), nullable=False),
            sa.Column("until", sa.Date(), nullable=True),
            sa.Column("template", sa.JSON(), nullable=False),
            sa.Column("reminder_offsets", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_repeat_rules_user_id", "repeat_rules", ["user_id"])
    if not _has_table("repeat_skips"):
        op.create_table(
            "repeat_skips",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "repeat_rule_id",
                sa.Integer(),
                sa.ForeignKey("repeat_rules.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("index_date", sa.Date(), nullable=False),
            sa.UniqueConstraint("repeat_rule_id", "index_date"),
        )
        op.create_index("ix_repeat_skips_repeat_rule_id", "repeat_skips", ["repeat_rule_id"])

    for table in OCCURRENCE_TABLES:
        existing = _columns(table)
        with op.batch_alter_table(table) as batch:
            if "repeat_rule_id" not in existing:
                batch.add_column(
                    sa.Column(
                        "repeat_rule_id",
                        sa.Integer(),
                        sa.ForeignKey(
                            "repeat_rules.id",
                            ondelete="SET NULL",
                            name=f"fk_{table}_repeat_rule_id",
                        ),
                        nullable=True,
                    )
                )
            if "repeat_index_date" not in existing:
                batch.add_column(sa.Column("repeat_index_date", sa.Date(), nullable=True))
            if "repeat_detached" not in existing:
                batch.add_column(
                    sa.Column(
                        "repeat_detached", sa.Boolean(), nullable=False, server_default=sa.false()
                    )
                )
        op.create_index(
            f"ix_{table}_repeat_rule_id", table, ["repeat_rule_id"], if_not_exists=True
        )
        op.create_index(
            f"uq_{table}_repeat_occurrence",
            table,
            ["repeat_rule_id", "repeat_index_date"],
            unique=True,
            if_not_exists=True,
        )


def downgrade() -> None:
    for table in OCCURRENCE_TABLES:
        op.drop_index(f"uq_{table}_repeat_occurrence", table_name=table, if_exists=True)
        op.drop_index(f"ix_{table}_repeat_rule_id", table_name=table, if_exists=True)
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"fk_{table}_repeat_rule_id", type_="foreignkey")
            batch.drop_column("repeat_detached")
            batch.drop_column("repeat_index_date")
            batch.drop_column("repeat_rule_id")
    op.drop_index("ix_repeat_skips_repeat_rule_id", table_name="repeat_skips", if_exists=True)
    op.drop_table("repeat_skips")
    op.drop_index("ix_repeat_rules_user_id", table_name="repeat_rules", if_exists=True)
    op.drop_table("repeat_rules")
