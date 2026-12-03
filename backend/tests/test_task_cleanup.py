"""Covers the orphan-Task cleanup migration's CLEANUP_SQL against an in-memory
scenario, loading the migration file directly so the query under test is the
exact query that runs against the real database -- not a copy that could drift.
"""

import importlib.util
from pathlib import Path

from sqlalchemy import text

MIGRATION_PATH = (
    Path(__file__).resolve().parent.parent
    / "alembic"
    / "versions"
    / "39e8fd1e6386_cleanup_routine_orphaned_tasks.py"
)


def _load_cleanup_sql() -> str:
    spec = importlib.util.spec_from_file_location("cleanup_migration", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CLEANUP_SQL


