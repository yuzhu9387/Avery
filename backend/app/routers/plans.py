from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import Plan, User
from app.schemas.plan import PlanCreate, PlanOut, PlanUpdate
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
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)
):
    plans = await service.list_plans(session, user.id)
    return [service.plan_payload(plan) for plan in plans]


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
    return service.plan_payload(plan)


@router.get("/{plan_id}", response_model=PlanOut)
async def get_plan(
    plan_id: int,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return service.plan_payload(await _plan_or_404(session, plan_id, user))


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
    return service.plan_payload(plan)
