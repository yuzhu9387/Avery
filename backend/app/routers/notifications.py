"""The notification dropdown beside the avatar.

Delivery is in-app: the reminder sweep setting `sent_at` is the delivery, so a
notification is simply a sent, undismissed reminder. Reading one is
`PATCH /api/reminders/{id}` with `{"read": true}`; dismissing one sets
`dismissed_at` the same way.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import User
from app.schemas.notification import NotificationOut, ReadAllOut
from app.services import reminders as service

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return await service.list_notifications(session, user.id, limit=limit)


@router.post("/read-all", response_model=ReadAllOut)
async def read_all(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return {"updated": await service.mark_all_read(session, user.id, datetime.now())}
