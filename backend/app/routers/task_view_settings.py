from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import User
from app.schemas.task_view_settings import TaskViewSettingsDoc
from app.services import task_view_settings as service

router = APIRouter(prefix="/api/task-view-settings", tags=["task-view-settings"])


@router.get("", response_model=TaskViewSettingsDoc)
async def get_task_view_settings(session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    return await service.get_settings(session, user.id)


@router.put("", response_model=TaskViewSettingsDoc)
async def put_task_view_settings(data: TaskViewSettingsDoc,
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)):
    return await service.put_settings(session, user.id, data)
