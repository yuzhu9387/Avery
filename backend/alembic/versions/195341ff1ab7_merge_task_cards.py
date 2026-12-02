"""merge task cards into their task

A task card (kind='task' event) used to store its own title, notes and completion
beside its Task's, with sync running one way only — so the two drifted (production
event 1908: task done, card not; card notes empty; card title corrupted by a paste).
From here on a card reads those three from its task (Event.effective_*) and the card
row keeps no copy. See docs/superpowers/specs/2026-12-01-task-card-merge-design.md.

This migration repairs existing drift into the task, then empties the card copies:

- notes: card notes the task lacks move over; differing notes are appended under a
  blank line (the same rule as services.events._append_notes), so no text is lost.
- completion: a completed card's task becomes done with the card's finish time; an
  archived task keeps its status but records the finish, so its card still shows
  done.
- title: the task's name wins by construction — clearing the card copy is the repair.
- tags are untouched: they stay on the card by design.

The SQL is exposed as module constants so tests/test_task_card_merge.py runs exactly
these statements. It is portable between SQLite and Postgres: correlated subqueries
in UPDATE, `||` for concatenation, and a literal newline inside the string literal.

Revision ID: 195341ff1ab7
Revises: b3f8c1d47e02
"""

import sqlalchemy as sa

from alembic import op

revision = "195341ff1ab7"
down_revision = "b3f8c1d47e02"
branch_labels = None
depends_on = None

_CARD_NOTES = (
    "SELECT e.notes FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' "
    "AND e.notes <> '' AND e.notes <> tasks.notes ORDER BY e.id LIMIT 1"
)
_CARD_DONE_AT = (
    "SELECT e.completed_at FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' "
    "AND e.completed_at IS NOT NULL ORDER BY e.completed_at LIMIT 1"
)
_HAS_DONE_CARD = (
    "EXISTS (SELECT 1 FROM events e WHERE e.task_id = tasks.id AND e.kind = 'task' "
    "AND e.completed_at IS NOT NULL)"
)

# Tasks whose cards carry two or more DIFFERENT non-empty notes, each also differing
# from the task's own. The notes step folds in only one card's notes and the last
# step clears every card, so such a task would silently lose text. Production has
# none (measured: no task with two cards), but the upgrade refuses rather than drops
# notes if one has appeared — resolve those by hand, then rerun.
NOTES_CONFLICT_SQL = (
    "SELECT tasks.id FROM tasks WHERE ("
    "SELECT COUNT(DISTINCT e.notes) FROM events e WHERE e.task_id = tasks.id "
    "AND e.kind = 'task' AND e.notes <> '' AND e.notes <> tasks.notes) > 1 "
    "ORDER BY tasks.id"
)

UPGRADE_STATEMENTS: list[str] = [
    # 1. notes
    f"UPDATE tasks SET notes = CASE WHEN notes = '' THEN ({_CARD_NOTES}) "
    f"ELSE notes || '\n\n' || ({_CARD_NOTES}) END "
    f"WHERE EXISTS ({_CARD_NOTES})",
    # 2. completion: an open task with a completed card becomes done
    f"UPDATE tasks SET status = 'done', completed_at = ({_CARD_DONE_AT}) "
    f"WHERE status NOT IN ('done', 'archived') AND {_HAS_DONE_CARD}",
    # 3. completion: an archived task records the finish but stays archived
    f"UPDATE tasks SET completed_at = ({_CARD_DONE_AT}) "
    f"WHERE status = 'archived' AND completed_at IS NULL AND {_HAS_DONE_CARD}",
    # 4. empty the card copies; tags untouched
    "UPDATE events SET title = '', notes = '', completed_at = NULL "
    "WHERE kind = 'task' AND task_id IS NOT NULL",
]

DOWNGRADE_STATEMENTS: list[str] = [
    "UPDATE events SET "
    "title = (SELECT t.name FROM tasks t WHERE t.id = events.task_id), "
    "notes = (SELECT t.notes FROM tasks t WHERE t.id = events.task_id), "
    "completed_at = (SELECT t.completed_at FROM tasks t WHERE t.id = events.task_id) "
    "WHERE kind = 'task' AND task_id IS NOT NULL",
]


def upgrade() -> None:
    conflicts = [row[0] for row in op.get_bind().execute(sa.text(NOTES_CONFLICT_SQL))]
    if conflicts:
        raise RuntimeError(
            f"tasks {conflicts} have several cards with different notes; merging would "
            "keep only one card's notes. Combine them onto the task by hand, then rerun."
        )
    for sql in UPGRADE_STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    for sql in DOWNGRADE_STATEMENTS:
        op.execute(sql)
