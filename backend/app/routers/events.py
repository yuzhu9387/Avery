from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import User
from app.schemas.event import EventCreate, EventMove, EventOut, EventSeriesOut, EventUpdate
from app.schemas.repeat import RepeatChangeOut, RepeatSet, Scope, SeriesReminderChange, SeriesReminderOut
from app.services import repeat as repeat_service
from app.services import events as service
from app.services.calendar_links import RefreshFailed
from app.services.google_calendar import PushFailed, PushUnsupported
from app.services.tags import UnknownTagIds

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[EventOut])
async def list_events(
    start: datetime | None = None,
    end: datetime | None = None,
    task_id: int | None = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return await service.list_events(session, user.id, start=start, end=end, task_id=task_id)


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def create_event(data: EventCreate, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        return await service.create_event(session, data, user.id)
    except service.TaskNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except UnknownTagIds as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown tag ids: {exc}")
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@router.post("/roll-over", status_code=status.HTTP_410_GONE)
async def roll_over():
    """Moving unfinished to-dos is a task operation now that tasks and events are
    peers; kept as a pointer for older clients."""
    raise HTTPException(status.HTTP_410_GONE, "moved: POST /api/tasks/re-plan")


@router.get("/{event_id}", response_model=EventOut)
async def get_event(event_id: int, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    event = await service.get_event(session, event_id, user.id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return event


@router.patch("/{event_id}", response_model=EventOut)
async def update_event(
    event_id: int, data: EventUpdate, scope: Scope = "this",
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)
):
    try:
        event = await service.update_event(session, event_id, data, user.id, scope)
    except service.TaskNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except UnknownTagIds as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown tag ids: {exc}")
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except PushUnsupported as exc:
        # Not a gateway problem — the edit is impossible, not merely failing now.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except PushFailed as exc:
        # The provider refused the write-back, so nothing changed locally either.
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    except RefreshFailed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return event


@router.put("/{event_id}/repeat", response_model=RepeatChangeOut)
async def set_repeat(event_id: int, data: RepeatSet, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    """Start, change or stop this event's series. A change applies from today on
    (the past is left as it was); null stops it from this occurrence on."""
    try:
        result = await service.set_repeat(session, event_id, user.id, data.repeat)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return result


@router.post("/{event_id}/series-reminders", response_model=SeriesReminderOut)
async def change_series_reminder(event_id: int, data: SeriesReminderChange,
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)):
    """Add or remove "N minutes before" for this event's whole series (or this
    occurrence and the ones after it); later occurrences get it too."""
    row = await service.get_event(session, event_id, user.id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    try:
        rule = await repeat_service.change_series_reminder(
            session, row, data.offset_minutes, data.action == "add", data.scope
        )
    except repeat_service.NotInSeries as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    await session.commit()
    return SeriesReminderOut(rule_id=rule.id, reminder_offsets=list(rule.reminder_offsets))


@router.get("/{event_id}/series", response_model=EventSeriesOut)
async def event_series(event_id: int, today: date | None = None,
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)):
    """The other occurrences of this event's series: the next 10 and the last 10."""
    result = await service.event_series(session, event_id, user.id, today)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return result


@router.post("/{event_id}/move", response_model=EventOut)
async def move_event(event_id: int, data: EventMove, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        event = await service.move_event(session, event_id, data.start_at, user.id)
    except PushUnsupported as exc:
        # Not a gateway problem — the edit is impossible, not merely failing now.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except PushFailed as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    except RefreshFailed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return event


@router.post("/{event_id}/complete", response_model=EventOut)
async def complete_event(event_id: int, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    event = await service.complete_event(session, event_id, user.id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return event


@router.post("/{event_id}/uncomplete", response_model=EventOut)
async def uncomplete_event(event_id: int, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    event = await service.uncomplete_event(session, event_id, user.id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return event


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(event_id: int, scope: Scope = "this",
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        deleted = await service.delete_event(session, event_id, user.id, scope)
    except PushUnsupported as exc:
        # Not a gateway problem — the edit is impossible, not merely failing now.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except PushFailed as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    except RefreshFailed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
