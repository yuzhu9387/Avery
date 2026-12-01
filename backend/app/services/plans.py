"""Plans: the plan row, its criteria and phases, its items and check-ins.

Nothing here touches the calendar — that is `plan_calendar`. This module owns
what a plan *says*; `plan_progress` works out what that means today.
"""

import secrets
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Plan, PlanCheckin, PlanItem
from app.models.plan import ItemKind, PlanStatus
from app.schemas.plan import CheckinIn, CheckinUpdate, ItemIn, ItemUpdate, PlanCreate, PlanUpdate
from app.services import tags as tag_service


class PlanClosed(Exception):
    """Raised when a finished plan is asked to change shape. Reopen it first."""


class InvalidPlan(ValueError):
    """Raised for a plan that parses but does not make sense."""


# Fields that change what the plan *is*, as opposed to how it is described.
# A finished plan keeps its description editable and its structure frozen.
_STRUCTURAL_FIELDS = frozenset(
    {"phases", "start_date", "end_date", "tag_ids", "default_start_time", "default_minutes"}
)


def _new_id(taken: set[str]) -> str:
    while True:
        candidate = secrets.token_hex(4)
        if candidate not in taken:
            return candidate


def merge_ids(existing: list[dict], incoming: list[dict]) -> list[dict]:
    """Give every incoming entry an id, keeping the ones that name an existing entry.

    A criterion's grade and a "schedule this phase" both refer to an entry by id,
    so an edit that rewords an entry must not silently turn it into a different
    one. An id the client made up — or one that was dropped earlier — is not
    honoured: it gets a fresh id, never a recycled one.
    """
    known = {entry["id"] for entry in existing}
    taken = set(known) | {e["id"] for e in incoming if e.get("id")}
    merged: list[dict] = []
    used: set[str] = set()
    for entry in incoming:
        entry = dict(entry)
        current = entry.get("id")
        if not current or current not in known or current in used:
            current = _new_id(taken)
            taken.add(current)
        used.add(current)
        entry["id"] = current
        merged.append(entry)
    return merged


def validate_phases(phases: list[dict]) -> None:
    """Phases are date ranges that group items, so "the phase containing this day"
    must be one phase or none."""
    spans = []
    for phase in phases:
        start = date.fromisoformat(phase["start_date"])
        end = date.fromisoformat(phase["end_date"])
        if end < start:
            raise InvalidPlan(f"phase {phase['name']!r} ends before it starts")
        spans.append((start, end, phase["name"]))
    spans.sort()
    for (_, prev_end, prev_name), (start, _, name) in zip(spans, spans[1:]):
        if start <= prev_end:
            raise InvalidPlan(f"phases {prev_name!r} and {name!r} overlap")


def _criteria_dicts(criteria) -> list[dict]:
    return [c.model_dump() for c in criteria]


def _phase_dicts(phases) -> list[dict]:
    return [p.model_dump(mode="json") for p in phases]


async def list_plans(session: AsyncSession, user_id: int) -> list[Plan]:
    stmt = (
        select(Plan)
        .where(Plan.user_id == user_id)
        .order_by(Plan.created_at.desc(), Plan.id.desc())
    )
    return list((await session.scalars(stmt)).all())


async def get_plan(session: AsyncSession, plan_id: int, user_id: int) -> Plan | None:
    """Another user's plan is indistinguishable from no plan at all."""
    stmt = select(Plan).where(Plan.id == plan_id, Plan.user_id == user_id)
    return (await session.scalars(stmt)).first()


async def create_plan(session: AsyncSession, data: PlanCreate, user_id: int) -> Plan:
    await tag_service.assert_tags_exist(session, data.tag_ids, user_id)
    phases = merge_ids([], _phase_dicts(data.phases))
    validate_phases(phases)

    plan = Plan(
        user_id=user_id,
        title=data.title,
        goal=data.goal,
        why=data.why,
        status=PlanStatus.DONE if data.status == "done" else PlanStatus.DRAFT,
        outcome=data.outcome,
        start_date=data.start_date,
        end_date=data.end_date,
        tag_ids=list(data.tag_ids),
        default_start_time=data.default_start_time,
        default_minutes=data.default_minutes,
        criteria=merge_ids([], _criteria_dicts(data.criteria)),
        phases=phases,
        retro=data.retro,
    )
    if plan.status == PlanStatus.DONE:
        plan.closed_on = data.closed_on or date.today()
    plan.items = [PlanItem(**item.model_dump()) for item in data.items]
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return plan


async def update_plan(
    session: AsyncSession, plan_id: int, data: PlanUpdate, user_id: int
) -> Plan | None:
    plan = await get_plan(session, plan_id, user_id)
    if plan is None:
        return None
    fields = data.model_dump(exclude_unset=True)

    # Everything is validated against the prospective values before the row is
    # touched — a failed check must not leave a dirty object in a shared session.
    if plan.status == PlanStatus.DONE and _STRUCTURAL_FIELDS & fields.keys():
        raise PlanClosed()
    if "tag_ids" in fields:
        await tag_service.assert_tags_exist(session, fields["tag_ids"], user_id)
    if "phases" in fields:
        fields["phases"] = merge_ids(plan.phases, _phase_dicts(data.phases))
        validate_phases(fields["phases"])
    if "criteria" in fields:
        fields["criteria"] = merge_ids(plan.criteria, _criteria_dicts(data.criteria))

    for key, value in fields.items():
        setattr(plan, key, value)
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)
    return plan


def plan_payload(plan: Plan) -> dict:
    """The plan as the API returns it."""
    return {
        "id": plan.id,
        "title": plan.title,
        "goal": plan.goal,
        "why": plan.why,
        "status": plan.status,
        "outcome": plan.outcome,
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "closed_on": plan.closed_on,
        "tag_ids": plan.tag_ids,
        "default_start_time": plan.default_start_time,
        "default_minutes": plan.default_minutes,
        "criteria": plan.criteria,
        "phases": plan.phases,
        "retro": plan.retro,
        "final": plan.final,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
        "item_count": len(plan.items),
    }


def detail_payload(plan: Plan) -> dict:
    return {**plan_payload(plan), "items": list(plan.items), "checkins": list(plan.checkins)}


# ---------------------------------------------------------------------- items


def _require_open(plan: Plan) -> None:
    if plan.status == PlanStatus.DONE:
        raise PlanClosed()


async def add_items(session: AsyncSession, plan: Plan, items: list[ItemIn]) -> list[PlanItem]:
    _require_open(plan)
    rows = [PlanItem(plan_id=plan.id, **item.model_dump()) for item in items]
    session.add_all(rows)
    plan.updated_at = datetime.now()
    await session.commit()
    for row in rows:
        await session.refresh(row)
    await session.refresh(plan)
    return rows


async def get_item(session: AsyncSession, item_id: int, user_id: int) -> PlanItem | None:
    """Scoped through the plan: another user's item is indistinguishable from none."""
    stmt = (
        select(PlanItem)
        .join(Plan, PlanItem.plan_id == Plan.id)
        .where(PlanItem.id == item_id, Plan.user_id == user_id)
    )
    return (await session.scalars(stmt)).first()


def check_item_update(item: PlanItem, plan: Plan, fields: dict) -> None:
    """Everything that can refuse an item edit, checked before anything is written."""
    # A finished plan is a record. The one thing still worth adding to a record
    # is what actually happened.
    if plan.status == PlanStatus.DONE and fields.keys() - {"result"}:
        raise PlanClosed()
    kind = fields.get("kind", item.kind)
    title = fields.get("title", item.title)
    if kind == ItemKind.SESSION and not title.strip():
        raise InvalidPlan("a session needs a title")


async def update_item(session: AsyncSession, item: PlanItem, data: ItemUpdate) -> PlanItem:
    plan = await session.get(Plan, item.plan_id)
    fields = data.model_dump(exclude_unset=True)
    check_item_update(item, plan, fields)
    for key, value in fields.items():
        setattr(item, key, value)
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(item)
    return item


async def delete_item(session: AsyncSession, item: PlanItem) -> None:
    plan = await session.get(Plan, item.plan_id)
    _require_open(plan)
    await session.delete(item)
    plan.updated_at = datetime.now()
    await session.commit()
    await session.refresh(plan)


# ------------------------------------------------------------------ check-ins


async def add_checkin(session: AsyncSession, plan: Plan, data: CheckinIn) -> PlanCheckin:
    _require_open(plan)
    checkin = PlanCheckin(
        plan_id=plan.id,
        day=data.day or date.today(),
        note=data.note,
        decision=data.decision,
        snapshot={},
    )
    session.add(checkin)
    await session.commit()
    await session.refresh(checkin)
    await session.refresh(plan)
    return checkin


async def get_checkin(session: AsyncSession, checkin_id: int, user_id: int) -> PlanCheckin | None:
    stmt = (
        select(PlanCheckin)
        .join(Plan, PlanCheckin.plan_id == Plan.id)
        .where(PlanCheckin.id == checkin_id, Plan.user_id == user_id)
    )
    return (await session.scalars(stmt)).first()


async def update_checkin(
    session: AsyncSession, checkin: PlanCheckin, data: CheckinUpdate
) -> PlanCheckin:
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(checkin, key, value)
    await session.commit()
    await session.refresh(checkin)
    return checkin


async def delete_checkin(session: AsyncSession, checkin: PlanCheckin) -> None:
    plan = await session.get(Plan, checkin.plan_id)
    await session.delete(checkin)
    await session.commit()
    await session.refresh(plan)
