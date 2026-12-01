"""Plans: the plan row, its criteria and phases, its items and check-ins.

Nothing here touches the calendar — that is `plan_calendar`. This module owns
what a plan *says*; `plan_progress` works out what that means today.
"""

import secrets
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Plan, PlanCheckin, PlanItem, Task
from app.models.event import EventKind
from app.models.plan import ItemKind, PlanStatus
from app.models.task import TaskStatus
from app.schemas.plan import CheckinIn, CheckinUpdate, ItemIn, ItemUpdate, PlanCreate, PlanUpdate
from app.services import plan_progress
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


# ------------------------------------------------------------- derived values


def is_live(task: Task | None) -> bool:
    """Archiving a plan's task without ever finishing it lets go of it: the item
    behaves as if it had none. A task finished and later archived is still the
    record that the session happened."""
    if task is None:
        return False
    return not (task.status == TaskStatus.ARCHIVED and task.completed_at is None)


async def load_facts(session: AsyncSession, plan: Plan) -> dict[int, plan_progress.ItemFacts]:
    """Everything `plan_progress` needs about each item's task and card: two
    queries for the whole plan, whatever its size.

    Completion is read from the Task only, never from the card's own row — the
    card-merge work makes the Task the single owner of it, and reading the task
    is right both before and after that lands.
    """
    task_ids = {item.task_id for item in plan.items if item.task_id is not None}
    tasks: dict[int, Task] = {}
    cards: dict[int, Event] = {}
    if task_ids:
        for task in (
            await session.scalars(
                select(Task).where(Task.id.in_(task_ids), Task.user_id == plan.user_id)
            )
        ).all():
            tasks[task.id] = task
        card_rows = await session.scalars(
            select(Event)
            .where(
                Event.task_id.in_(task_ids),
                Event.user_id == plan.user_id,
                Event.kind == EventKind.TASK,
            )
            .order_by(Event.start_at, Event.id)
        )
        for card in card_rows.all():
            cards.setdefault(card.task_id, card)

    facts: dict[int, plan_progress.ItemFacts] = {}
    for item in plan.items:
        task = tasks.get(item.task_id) if item.task_id is not None else None
        live = is_live(task)
        card = cards.get(task.id) if live else None
        done = live and task.completed_at is not None
        facts[item.id] = plan_progress.ItemFacts(
            id=item.id,
            kind=item.kind,
            skipped=item.skipped,
            day=item.day,
            start_time=item.start_time,
            duration_minutes=item.duration_minutes,
            has_live_task=live,
            task_done=done,
            card_start=card.start_at if card else None,
            card_end=card.end_at if card else None,
            card_complete=done,
        )
    return facts


def as_of_for(plan: Plan, today: date | None) -> date:
    """A finished plan is read as of the day it closed, so it stops collecting
    missed sessions afterwards."""
    if plan.status == PlanStatus.DONE and plan.closed_on is not None:
        return plan.closed_on
    return today or date.today()


def _start_for_check_ins(plan: Plan) -> date | None:
    if plan.start_date is not None:
        return plan.start_date
    days = [item.day for item in plan.items if item.kind == ItemKind.SESSION]
    return min(days, default=None)


def compute_progress(
    plan: Plan, facts: dict[int, plan_progress.ItemFacts], today: date | None
) -> dict:
    as_of = as_of_for(plan, today)
    prog = plan_progress.progress(
        list(facts.values()),
        plan.status,
        as_of,
        plan.phases,
        plan.default_start_time,
        plan.default_minutes,
    )
    prog["health"] = plan_progress.health(prog["adherence"], plan.status)
    prog["check_in_due"] = plan_progress.check_in_due(
        plan.status,
        plan.phases,
        [c.day for c in plan.checkins],
        _start_for_check_ins(plan),
        as_of,
    )
    if plan.status == PlanStatus.DONE and plan.final:
        # The frozen numbers win: a finished plan reads the same next year.
        for key in ("total", "done", "skipped", "due", "missed", "adherence"):
            prog[key] = plan.final[key]
    return prog


def item_payload(
    item: PlanItem,
    plan: Plan,
    facts: dict[int, plan_progress.ItemFacts],
    tasks_completed_at: dict[int, datetime],
    event_ids: dict[int, int],
    today: date | None,
) -> dict:
    fact = facts[item.id]
    day, start, end = plan_progress.effective_slot(
        fact, plan.default_start_time, plan.default_minutes
    )
    live_task = item.task_id if fact.has_live_task else None
    return {
        "id": item.id,
        "plan_id": item.plan_id,
        "day": item.day,
        "start_time": item.start_time,
        "duration_minutes": item.duration_minutes,
        "kind": item.kind,
        "label": item.label,
        "title": item.title,
        "detail": item.detail,
        "result": item.result,
        "skipped": item.skipped,
        "sort_order": item.sort_order,
        "task_id": item.task_id,
        "event_id": event_ids.get(live_task) if live_task is not None else None,
        "state": plan_progress.item_state(
            fact, plan.status, as_of_for(plan, today),
            plan.default_start_time, plan.default_minutes,
        ),
        "effective_day": day,
        "effective_start": start,
        "effective_end": end,
        "completed_at": tasks_completed_at.get(live_task) if live_task is not None else None,
    }


async def _task_extras(
    session: AsyncSession, plan: Plan
) -> tuple[dict[int, datetime], dict[int, int]]:
    """completed_at per task and the first card id per task, for item payloads."""
    task_ids = {item.task_id for item in plan.items if item.task_id is not None}
    if not task_ids:
        return {}, {}
    completed = {
        task_id: completed_at
        for task_id, completed_at in (
            await session.execute(
                select(Task.id, Task.completed_at).where(
                    Task.id.in_(task_ids), Task.user_id == plan.user_id
                )
            )
        ).all()
        if completed_at is not None
    }
    event_ids: dict[int, int] = {}
    for task_id, event_id in (
        await session.execute(
            select(Event.task_id, Event.id)
            .where(
                Event.task_id.in_(task_ids),
                Event.user_id == plan.user_id,
                Event.kind == EventKind.TASK,
            )
            .order_by(Event.start_at, Event.id)
        )
    ).all():
        event_ids.setdefault(task_id, event_id)
    return completed, event_ids


async def items_payload(
    session: AsyncSession, plan: Plan, items: list[PlanItem], today: date | None = None
) -> list[dict]:
    facts = await load_facts(session, plan)
    completed, event_ids = await _task_extras(session, plan)
    return [item_payload(item, plan, facts, completed, event_ids, today) for item in items]


def _plan_fields(plan: Plan) -> dict:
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


async def plan_payload(
    session: AsyncSession, plan: Plan, today: date | None = None, *, detail: bool = False
) -> dict:
    """The plan as the API returns it, with its progress as of `today`."""
    facts = await load_facts(session, plan)
    payload = {**_plan_fields(plan), "progress": compute_progress(plan, facts, today)}
    if detail:
        completed, event_ids = await _task_extras(session, plan)
        payload["items"] = [
            item_payload(item, plan, facts, completed, event_ids, today) for item in plan.items
        ]
        payload["checkins"] = list(plan.checkins)
    return payload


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
    facts = await load_facts(session, plan)
    frozen = plan_progress.snapshot(compute_progress(plan, facts, None))
    checkin = PlanCheckin(
        plan_id=plan.id,
        day=data.day or date.today(),
        note=data.note,
        decision=data.decision,
        snapshot=frozen,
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
