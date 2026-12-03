from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import Plan, User
from app.schemas.plan import (
    PlanTaskLink,
    PlanTaskUnlinkOut,
    CheckinIn,
    CheckinOut,
    CheckinUpdate,
    DeleteOut,
    FinishIn,
    PlanCreate,
    PlanDetail,
    PlanOut,
    PlanTaskIn,
    PlanTaskOut,
    PlanTaskUpdate,
    PlanUpdate,
)
from app.services import plan_tasks
from app.services import plans as service
from app.services import tags as tag_service

router = APIRouter(prefix="/api/plans", tags=["plans"])
task_router = APIRouter(prefix="/api/plan-tasks", tags=["plans"])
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
    if "tag_ids" in data.model_fields_set:
        await plan_tasks.retag(session, plan, user.id)
    return await service.plan_payload(session, plan)


@router.post("/{plan_id}/start", response_model=PlanDetail)
async def start_plan(
    plan_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    try:
        await service.start_plan(session, plan)
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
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
        await plan_tasks.finish(session, plan, data)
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
        await plan_tasks.reopen(session, plan)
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
    return {"tasks_archived": await plan_tasks.delete_plan(session, plan)}


# ----------------------------------------------------------------- plan tasks


@router.post(
    "/{plan_id}/tasks", response_model=list[PlanTaskOut], status_code=status.HTTP_201_CREATED
)
async def add_tasks(
    plan_id: int,
    data: PlanTaskIn | list[PlanTaskIn],
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    plan = await _plan_or_404(session, plan_id, user)
    items = data if isinstance(data, list) else [data]
    try:
        tasks = await service.new_tasks(session, plan, items)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    return await service.tasks_payload(session, plan, tasks)


@router.post("/{plan_id}/tasks/link", response_model=list[PlanTaskOut])
async def link_tasks(
    plan_id: int,
    data: PlanTaskLink,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Bring existing to-dos into the plan as they are (see the service)."""
    plan = await _plan_or_404(session, plan_id, user)
    try:
        tasks = await service.link_tasks(session, plan, data.task_ids)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    except service.UnknownTasks as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except service.TasksInAnotherPlan as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return await service.tasks_payload(session, plan, tasks)


@router.post("/{plan_id}/tasks/unlink", response_model=PlanTaskUnlinkOut)
async def unlink_tasks(
    plan_id: int,
    data: PlanTaskLink,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    """Let tasks go from the plan; the to-dos themselves are left untouched."""
    plan = await _plan_or_404(session, plan_id, user)
    try:
        ids = await service.unlink_tasks(session, plan, data.task_ids)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    except service.UnknownTasks as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    return {"unlinked": ids}


async def _plan_task_or_404(session: AsyncSession, task_id: int, user: User):
    found = await service.get_plan_task(session, task_id, user.id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "plan task not found")
    return found


@task_router.patch("/{task_id}", response_model=PlanTaskOut)
async def update_task(
    task_id: int,
    data: PlanTaskUpdate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    task, plan = await _plan_task_or_404(session, task_id, user)
    try:
        task = await plan_tasks.edit_task(session, task, plan, data, user.id)
    except service.PlanClosed:
        raise HTTPException(status.HTTP_409_CONFLICT, _CLOSED)
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    return (await service.tasks_payload(session, plan, [task]))[0]


@task_router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    task, plan = await _plan_task_or_404(session, task_id, user)
    try:
        await plan_tasks.remove_task(session, task, plan, user.id)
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
    try:
        return await service.update_checkin(session, checkin, data)
    except service.InvalidPlan as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@checkin_router.delete("/{checkin_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_checkin(
    checkin_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    checkin = await _checkin_or_404(session, checkin_id, user)
    await service.delete_checkin(session, checkin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
