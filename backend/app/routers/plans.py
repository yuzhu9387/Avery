from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_agent_scope, get_current_user
from app.models import Plan, User
from app.models.event import EventSource
from app.schemas.plan import (
    CheckinIn,
    CheckinOut,
    CheckinUpdate,
    DeleteOut,
    FinishIn,
    ItemIn,
    ItemOut,
    ItemUpdate,
    PlanCreate,
    PlanDetail,
    PlanOut,
    PlanUpdate,
    ScheduleIn,
    ShiftIn,
)
from app.services import plan_calendar
from app.services import plans as service
from app.services import tags as tag_service

router = APIRouter(prefix="/api/plans", tags=["plans"])
item_router = APIRouter(prefix="/api/plan-items", tags=["plans"])
checkin_router = APIRouter(prefix="/api/plan-checkins", tags=["plans"])

_CLOSED = "this plan is finished — reopen it to change its structure"


async def _plan_or_404(session: AsyncSession, plan_id: int, user: User) -> Plan:
    plan = await service.get_plan(session, plan_id, user.id)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "plan not found")
    return plan


@router.get("", response_model=list[PlanOut])
async def list_plans(
    today: date | None = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plans = await service.list_plans(session, user.id)
    return [await service.plan_payload(session, plan, today) for plan in plans]


@router.post("", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
async def create_plan(
    data: PlanCreate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        plan = await service.create_plan(session, data, user.id)
    except tag_service.UnknownTagIds as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown tag ids: {exc}")
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    return await service.plan_payload(session, plan)


@router.get("/{plan_id}", response_model=PlanDetail)
async def get_plan(
    plan_id: int,
    today: date | None = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    return await service.plan_payload(session, plan, today, detail=True)


@router.patch("/{plan_id}", response_model=PlanOut)
async def update_plan(
    plan_id: int,
    data: PlanUpdate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        plan = await service.update_plan(session, plan_id, data, user.id)
    except tag_service.UnknownTagIds as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown tag ids: {exc}")
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "plan not found")
    return await service.plan_payload(session, plan)


@router.post("/{plan_id}/schedule", response_model=PlanDetail)
async def schedule_plan(
    plan_id: int,
    data: ScheduleIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
    agent_scope: str | None = Depends(get_agent_scope),
):
    plan = await _plan_or_404(session, plan_id, user)
    # Cards made on an agent token say so, like every other agent-made event.
    source = EventSource.AGENT if agent_scope is not None else EventSource.MANUAL
    try:
        await plan_calendar.schedule(session, plan, data, source)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except plan_calendar.MissingTime as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    return await service.plan_payload(session, plan, detail=True)


@router.post("/{plan_id}/shift", response_model=PlanDetail)
async def shift_plan(
    plan_id: int,
    data: ShiftIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    try:
        await plan_calendar.shift(session, plan, data.days, data.from_day or date.today())
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    return await service.plan_payload(session, plan, detail=True)


@router.post("/{plan_id}/finish", response_model=PlanDetail)
async def finish_plan(
    plan_id: int,
    data: FinishIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    try:
        await plan_calendar.finish(session, plan, data)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, "this plan is already finished")
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    return await service.plan_payload(session, plan, detail=True)


@router.post("/{plan_id}/reopen", response_model=PlanDetail)
async def reopen_plan(
    plan_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    try:
        await plan_calendar.reopen(session, plan)
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return await service.plan_payload(session, plan, detail=True)


@router.delete("/{plan_id}", response_model=DeleteOut)
async def delete_plan(
    plan_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    removed, archived = await plan_calendar.delete_plan(session, plan)
    return {"cards_removed": removed, "tasks_archived": archived}


# ---------------------------------------------------------------------- items


@router.post(
    "/{plan_id}/items", response_model=list[ItemOut], status_code=status.HTTP_201_CREATED
)
async def add_items(
    plan_id: int,
    data: ItemIn | list[ItemIn],
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    items = data if isinstance(data, list) else [data]
    try:
        rows = await service.add_items(session, plan, items)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    return await service.items_payload(session, plan, rows)


async def _one_item(session: AsyncSession, item) -> dict:
    plan = await session.get(Plan, item.plan_id)
    return (await service.items_payload(session, plan, [item]))[0]


async def _item_or_404(session: AsyncSession, item_id: int, user: User):
    item = await service.get_item(session, item_id, user.id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "plan item not found")
    return item


@item_router.patch("/{item_id}", response_model=ItemOut)
async def update_item(
    item_id: int,
    data: ItemUpdate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    item = await _item_or_404(session, item_id, user)
    try:
        item = await plan_calendar.edit_item(session, item, data, user.id)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    return await _one_item(session, item)


@item_router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    item = await _item_or_404(session, item_id, user)
    try:
        await plan_calendar.remove_item(session, item, user.id)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ check-ins


@router.post(
    "/{plan_id}/checkins", response_model=CheckinOut, status_code=status.HTTP_201_CREATED
)
async def add_checkin(
    plan_id: int,
    data: CheckinIn,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    try:
        return await service.add_checkin(session, plan, data)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)


async def _checkin_or_404(session: AsyncSession, checkin_id: int, user: User):
    checkin = await service.get_checkin(session, checkin_id, user.id)
    if checkin is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "check-in not found")
    return checkin


@checkin_router.patch("/{checkin_id}", response_model=CheckinOut)
async def update_checkin(
    checkin_id: int,
    data: CheckinUpdate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    checkin = await _checkin_or_404(session, checkin_id, user)
    return await service.update_checkin(session, checkin, data)


@checkin_router.delete("/{checkin_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_checkin(
    checkin_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    checkin = await _checkin_or_404(session, checkin_id, user)
    await service.delete_checkin(session, checkin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
