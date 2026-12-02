import math
import re
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TaskField
from app.services.task_fields import list_fields

MAX_TEXT = 2000


class CustomFieldInvalid(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def _select_id(field: TaskField, value: Any, existing: Any) -> str:
    """An option id of this field. A hidden option is only accepted if it is already the stored value."""
    if not isinstance(value, str):
        raise CustomFieldInvalid(f"field {field.id}: expected an option id")
    by_id = {o["id"]: o for o in (field.options or [])}
    option = by_id.get(value)
    if option is None:
        raise CustomFieldInvalid(f"field {field.id}: unknown option id")
    if option.get("hidden"):
        already = existing == value or (isinstance(existing, list) and value in existing)
        if not already:
            raise CustomFieldInvalid(f"field {field.id}: option is hidden")
    return value


def _validate(field: TaskField, value: Any, existing: Any) -> tuple[bool, Any]:
    """Return (keep, normalized). keep=False means the key is removed."""
    kind = field.type
    if kind == "text":
        if not isinstance(value, str) or len(value) > MAX_TEXT:
            raise CustomFieldInvalid(f"field {field.id}: expected text of at most {MAX_TEXT} characters")
        # Empty text means the key is absent; whitespace-only is stored as given.
        return value != "", value
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise CustomFieldInvalid(f"field {field.id}: expected a number")
        if isinstance(value, float) and not math.isfinite(value):
            raise CustomFieldInvalid(f"field {field.id}: number must be finite")
        return True, value
    if kind == "date":
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value, re.ASCII):
            raise CustomFieldInvalid(f"field {field.id}: expected a YYYY-MM-DD date")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise CustomFieldInvalid(f"field {field.id}: expected a YYYY-MM-DD date")
        return True, value
    if kind == "single_select":
        return True, _select_id(field, value, existing)
    if kind == "multi_select":
        if not isinstance(value, list) or not value:
            raise CustomFieldInvalid(f"field {field.id}: expected a non-empty list of option ids")
        ids = [_select_id(field, v, existing) for v in value]
        if len(set(ids)) != len(ids):
            raise CustomFieldInvalid(f"field {field.id}: option ids must be distinct")
        return True, ids
    if kind == "checkbox":
        if not isinstance(value, bool):
            raise CustomFieldInvalid(f"field {field.id}: expected true or false")
        return value, True
    raise CustomFieldInvalid(f"field {field.id}: unsupported type")


async def merge_custom_fields(
    session: AsyncSession, user_id: int, current: dict, patch: dict
) -> dict:
    """Return a NEW dict: `current` with `patch` applied. Raises CustomFieldInvalid.

    Keys must name a non-hidden field of this user; another user's field id is
    indistinguishable from an unknown one. null (or checkbox false) removes a key.
    """
    result = dict(current or {})
    if not patch:
        return result
    fields = {str(f.id): f for f in await list_fields(session, user_id)}
    for key, value in patch.items():
        field = fields.get(key)
        if field is None or field.hidden:
            raise CustomFieldInvalid(f"unknown custom field: {key}")
        if value is None:
            result.pop(key, None)
            continue
        keep, normalized = _validate(field, value, result.get(key))
        if keep:
            result[key] = normalized
        else:
            result.pop(key, None)
    return result
