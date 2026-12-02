import secrets

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TaskField
from app.schemas.task_field import FieldOptionIn, TaskFieldCreate, TaskFieldUpdate

MAX_OPTIONS = 100
SELECT_TYPES = ("single_select", "multi_select")


class FieldConflict(Exception):
    """A non-hidden field of this user already has that name."""


class FieldInvalid(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


async def list_fields(session: AsyncSession, user_id: int) -> list[TaskField]:
    stmt = (
        select(TaskField)
        .where(TaskField.user_id == user_id)
        .order_by(TaskField.sort_order, TaskField.id)
    )
    return list((await session.scalars(stmt)).all())


async def get_field(session: AsyncSession, field_id: int, user_id: int) -> TaskField | None:
    stmt = select(TaskField).where(TaskField.id == field_id, TaskField.user_id == user_id)
    return (await session.scalars(stmt)).first()


async def _name_taken(
    session: AsyncSession, name: str, user_id: int, exclude_id: int | None
) -> bool:
    stmt = select(TaskField.id).where(
        TaskField.name == name, TaskField.user_id == user_id, TaskField.hidden.is_(False)
    )
    if exclude_id is not None:
        stmt = stmt.where(TaskField.id != exclude_id)
    return (await session.scalars(stmt)).first() is not None


def _new_option_id(taken: set[str]) -> str:
    # Options are never removed, so uniqueness against every existing id (hidden
    # included) is enough to guarantee an id is never reused.
    while True:
        candidate = "o" + secrets.token_hex(4)
        if candidate not in taken:
            return candidate


def _build_options(
    field_type: str, incoming: list[FieldOptionIn], existing: list[dict]
) -> list[dict]:
    if incoming and field_type not in SELECT_TYPES:
        raise FieldInvalid("options are only allowed on select fields")
    if len(incoming) > MAX_OPTIONS:
        raise FieldInvalid(f"a field can have at most {MAX_OPTIONS} options")
    existing_ids = {o["id"] for o in existing}
    seen: set[str] = set()
    for opt in incoming:
        if opt.id is None:
            continue
        if opt.id not in existing_ids:
            raise FieldInvalid(f"unknown option id: {opt.id}")
        if opt.id in seen:
            raise FieldInvalid(f"option id repeated: {opt.id}")
        seen.add(opt.id)
    dropped = existing_ids - seen
    if dropped:
        raise FieldInvalid("options cannot be removed, hide them instead")

    taken = set(existing_ids)
    out: list[dict] = []
    for opt in incoming:
        oid = opt.id
        if oid is None:
            oid = _new_option_id(taken)
            taken.add(oid)
        out.append({"id": oid, "name": opt.name, "color": opt.color, "hidden": opt.hidden})
    visible = [o["name"] for o in out if not o["hidden"]]
    if len(visible) != len(set(visible)):
        raise FieldInvalid("option names must be unique")
    return out


async def create_field(session: AsyncSession, data: TaskFieldCreate, user_id: int) -> TaskField:
    if await _name_taken(session, data.name, user_id, None):
        raise FieldConflict(data.name)
    options = _build_options(data.type, data.options, [])
    top = await session.scalar(
        select(func.max(TaskField.sort_order)).where(TaskField.user_id == user_id)
    )
    field = TaskField(
        user_id=user_id,
        name=data.name,
        type=data.type,
        options=options,
        sort_order=(top + 1.0) if top is not None else 1.0,
    )
    session.add(field)
    await session.commit()
    await session.refresh(field)
    return field


async def update_field(
    session: AsyncSession, field_id: int, data: TaskFieldUpdate, user_id: int
) -> TaskField | None:
    field = await get_field(session, field_id, user_id)
    if field is None:
        return None
    changes = data.model_dump(exclude_unset=True)
    new_name = changes.get("name", field.name)
    new_hidden = changes.get("hidden", field.hidden)
    if (("name" in changes) or ("hidden" in changes)) and not new_hidden:
        if await _name_taken(session, new_name, user_id, field.id):
            raise FieldConflict(new_name)
    if data.options is not None:
        field.options = _build_options(field.type, data.options, list(field.options or []))
    if "name" in changes:
        field.name = changes["name"]
    if "sort_order" in changes:
        field.sort_order = changes["sort_order"]
    if "hidden" in changes:
        field.hidden = changes["hidden"]
    await session.commit()
    await session.refresh(field)
    return field
