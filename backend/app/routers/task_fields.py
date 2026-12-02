from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import User
from app.schemas.task_field import TaskFieldCreate, TaskFieldOut, TaskFieldUpdate
from app.services import task_fields as service

router = APIRouter(prefix="/api/task-fields", tags=["task-fields"])


@router.get("", response_model=list[TaskFieldOut])
async def list_task_fields(session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    return await service.list_fields(session, user.id)


@router.post("", response_model=TaskFieldOut, status_code=status.HTTP_201_CREATED)
async def create_task_field(data: TaskFieldCreate, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        return await service.create_field(session, data, user.id)
    except service.FieldConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, f"field name already exists: {exc}")
    except service.FieldInvalid as exc:
        raise HTTPException(422, exc.detail)


@router.patch("/{field_id}", response_model=TaskFieldOut)
async def update_task_field(field_id: int, data: TaskFieldUpdate,
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        field = await service.update_field(session, field_id, data, user.id)
    except service.FieldConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, f"field name already exists: {exc}")
    except service.FieldInvalid as exc:
        raise HTTPException(422, exc.detail)
    if field is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "field not found")
    return field
