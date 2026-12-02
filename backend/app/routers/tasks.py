from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import User
from app.models.task import TaskStatus
from app.schemas.repeat import RepeatChangeOut, RepeatSet, Scope, SeriesReminderChange, SeriesReminderOut
from app.services import repeat as repeat_service
from app.schemas.task import (
    TaskCreate, TaskMove, TaskOut, TaskRePlan, TaskSeriesOut, TaskStats, TaskUpdate,
)
from app.services import tags as tag_service
from app.services import tasks as service
from app.services.task_values import CustomFieldInvalid

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    status_filter: TaskStatus | None = None,
    include_archived: bool = False,
    planned_from: date | None = None,
    planned_to: date | None = None,
    unscheduled: bool = False,
    overdue_on: date | None = None,
    collapse_series: bool = False,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    return await service.list_tasks(
        session,
        user.id,
        status=status_filter,
        include_archived=include_archived,
        planned_from=planned_from,
        planned_to=planned_to,
        unscheduled=unscheduled,
        overdue_on=overdue_on,
        collapse_series=collapse_series,
    )


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(data: TaskCreate, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        return await service.create_task(session, data, user.id)
    except tag_service.UnknownTagIds as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown tag ids: {exc}"
        )
    except CustomFieldInvalid as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.detail)
    except service.NeighbourNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@router.post("/re-plan", response_model=list[TaskOut])
async def re_plan(data: TaskRePlan, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        return await service.re_plan_tasks(session, data, user.id)
    except service.RePlanRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: int, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    task = await service.get_task(session, task_id, user.id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    return task


@router.get("/{task_id}/stats", response_model=TaskStats)
async def task_stats(
    task_id: int, today: date | None = None, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)
):
    stats = await service.task_stats(session, task_id, user.id, today)
    if stats is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    return stats


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(task_id: int, data: TaskUpdate, scope: Scope = "this",
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    try:
        task = await service.update_task(session, task_id, data, user.id, scope)
        if task is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
        return task
    except service.TaskRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except tag_service.UnknownTagIds as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown tag ids: {exc}"
        )
    except CustomFieldInvalid as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.detail)
    except ValueError as exc:  # repeat.RepeatRejected: a series edit that can't apply
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))


@router.put("/{task_id}/repeat", response_model=RepeatChangeOut)
async def set_repeat(task_id: int, data: RepeatSet, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    """Start, change or stop this task's series. A change applies from today on
    (the past is left as it was); null stops it from this occurrence on."""
    try:
        result = await service.set_repeat(session, task_id, user.id, data.repeat)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    return result


@router.post("/{task_id}/series-reminders", response_model=SeriesReminderOut)
async def change_series_reminder(task_id: int, data: SeriesReminderChange,
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)):
    """Add or remove "N minutes before" for this task's whole series (or this
    occurrence and the ones after it); later occurrences get it too."""
    row = await service.get_task(session, task_id, user.id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    try:
        rule = await repeat_service.change_series_reminder(
            session, row, data.offset_minutes, data.action == "add", data.scope
        )
    except repeat_service.NotInSeries as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    await session.commit()
    return SeriesReminderOut(rule_id=rule.id, reminder_offsets=list(rule.reminder_offsets))


@router.get("/{task_id}/series", response_model=TaskSeriesOut)
async def task_series(task_id: int, today: date | None = None,
    session: AsyncSession = Depends(get_session), user: User = Depends(get_current_user)):
    """The other occurrences of this task's series: the next 10 and the last 10."""
    result = await service.task_series(session, task_id, user.id, today)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    return result


@router.post("/{task_id}/move", response_model=TaskOut)
async def move_task(task_id: int, data: TaskMove, session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    if task_id in (data.after_id, data.before_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "a task cannot be moved relative to itself")
    try:
        task = await service.move_task(session, task_id, data, user.id)
    except service.NeighbourNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"task {task_id} not found")
    return task


@router.delete("/{task_id}", response_model=TaskOut, status_code=status.HTTP_200_OK)
async def delete_task(task_id: int, scope: Scope = "this",
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user)):
    """Archives: tasks are never hard-deleted. `scope` reaches further along a series."""
    task = await service.archive_task(session, task_id, user.id, scope)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "task not found")
    return task
