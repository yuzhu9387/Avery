"""routine skips and detached occurrences

Applying a routine change regenerates its occurrences over a chosen range, but must
leave alone any occurrence the user deleted or changed on its own. Neither can be
reconstructed after the fact — a deleted occurrence leaves no row, and an edited one
looks like any other — so both are recorded as they happen:

- routine_skips: one row per deleted occurrence, (user, block, day), unique.
- events.routine_detached: set when an occurrence is edited, moved, completed or
  reopened on its own.

See docs/superpowers/specs/2026-12-01-routine-draft-apply-design.md.

Revision ID: 22d8b03f48f1
Revises: 195341ff1ab7
"""

import sqlalchemy as sa

from alembic import op

revision = "22d8b03f48f1"
down_revision = "195341ff1ab7"
branch_labels = None
depends_on = None


def backfill_completed(connection) -> None:
    """Detach routine occurrences completed before detachment existed.

    Completing a routine occurrence was possible (through the API) before this
    revision, and a completion is a change the user made, so "apply to everything"
    must keep it. Unlike an edit, it is inferable after the fact: completed_at is on
    the row. Each such row is marked detached and given the skip a detachment now
    records, for its (block, start day).

    SQLAlchemy Core rather than raw SQL so the date taken from start_at is computed
    identically on SQLite and Postgres. Exposed for tests/test_routine_apply.py.
    """
    events = sa.table(
        "events",
        sa.column("id", sa.Integer),
        sa.column("user_id", sa.Integer),
        sa.column("routine_block_id", sa.Integer),
        sa.column("start_at", sa.DateTime),
        sa.column("completed_at", sa.DateTime),
        sa.column("source", sa.String),
        sa.column("routine_detached", sa.Boolean),
    )
    skips = sa.table(
        "routine_skips",
        sa.column("user_id", sa.Integer),
        sa.column("routine_block_id", sa.Integer),
        sa.column("day", sa.Date),
    )
    rows = connection.execute(
        sa.select(events.c.id, events.c.user_id, events.c.routine_block_id, events.c.start_at)
        .where(
            events.c.source == "routine",
            events.c.completed_at.is_not(None),
            events.c.routine_detached == sa.false(),
        )
    ).all()
    if not rows:
        return
    connection.execute(
        sa.update(events)
        .where(events.c.id.in_([row.id for row in rows]))
        .values(routine_detached=True)
    )
    existing = {
        (row.user_id, row.routine_block_id, row.day)
        for row in connection.execute(
            sa.select(skips.c.user_id, skips.c.routine_block_id, skips.c.day)
        ).all()
    }
    new = []
    for row in rows:
        key = (row.user_id, row.routine_block_id, row.start_at.date())
        if row.routine_block_id is not None and key not in existing:
            existing.add(key)
            new.append({"user_id": key[0], "routine_block_id": key[1], "day": key[2]})
    if new:
        connection.execute(sa.insert(skips), new)


def upgrade() -> None:
    # A local dev server runs Base.metadata.create_all at startup, so a dev SQLite
    # database can already hold routine_skips (with its index) before this runs —
    # observed: the hot-reloading dev server created it the moment the model existed.
    # create_all never adds columns, so routine_detached below is always ours to add.
    # Production runs `alembic upgrade head` before the app starts, so there the
    # table never pre-exists and this guard is a no-op.
    if not sa.inspect(op.get_bind()).has_table("routine_skips"):
        op.create_table(
            "routine_skips",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("routine_block_id", sa.Integer(), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.UniqueConstraint("user_id", "routine_block_id", "day"),
        )
        op.create_index("ix_routine_skips_user_id", "routine_skips", ["user_id"])
    with op.batch_alter_table("events") as batch:
        batch.add_column(
            sa.Column(
                "routine_detached", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )
    backfill_completed(op.get_bind())


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.drop_column("routine_detached")
    op.drop_index("ix_routine_skips_user_id", table_name="routine_skips")
    op.drop_table("routine_skips")
