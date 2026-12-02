import re
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TaskViewSettings
from app.schemas.task_view_settings import SortSpec, TaskViewSettingsDoc
from app.services import task_fields

_CF = re.compile(r"^cf:(\d+)$")


async def _live_cf_keys(session: AsyncSession, user_id: int) -> set[str]:
    fields = await task_fields.list_fields(session, user_id)
    return {f"cf:{f.id}" for f in fields if not f.hidden}


def _prune(doc: TaskViewSettingsDoc, live: set[str]) -> TaskViewSettingsDoc:
    """Drop cf:<id> references to missing/hidden fields. Built-in keys are kept."""

    def ok(key: str) -> bool:
        return not _CF.match(key) or key in live

    out = doc.model_copy(deep=True)
    for name in ("list", "kanban", "gantt", "date"):
        view = getattr(out.views, name)
        view.filters = [c for c in view.filters if ok(c.field)]
        if hasattr(view, "sort") and not ok(view.sort.key):
            view.sort = SortSpec()
        if hasattr(view, "group_by") and not ok(view.group_by):
            view.group_by = "category"
        if hasattr(view, "columns"):
            view.columns = [k for k in view.columns if ok(k)]
        if hasattr(view, "card_fields"):
            view.card_fields = [k for k in view.card_fields if ok(k)]
    return out


async def get_settings(session: AsyncSession, user_id: int) -> TaskViewSettingsDoc:
    row = await session.get(TaskViewSettings, user_id)
    try:
        doc = TaskViewSettingsDoc.model_validate(row.settings if row else {})
    except ValidationError:
        # An older or hand-edited shape: fall back to defaults instead of a 500.
        doc = TaskViewSettingsDoc()
    return _prune(doc, await _live_cf_keys(session, user_id))


async def put_settings(
    session: AsyncSession, user_id: int, doc: TaskViewSettingsDoc
) -> TaskViewSettingsDoc:
    payload = doc.model_dump(mode="json")
    row = await session.get(TaskViewSettings, user_id)
    if row is None:
        session.add(TaskViewSettings(user_id=user_id, settings=payload))
    else:
        row.settings = payload  # reassign: a JSON column does not track in-place edits
        row.updated_at = datetime.now()
    await session.commit()
    return _prune(doc, await _live_cf_keys(session, user_id))
