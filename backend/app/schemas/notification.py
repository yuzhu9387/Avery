from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class NotificationTarget(BaseModel):
    """What a notification is about, enough to draw its row and link to it."""

    kind: Literal["event", "task"]
    id: int
    title: str
    # The target's start: an event's start_at, a timed task's planned slot, an
    # untimed task's planned day at 09:00 (timed=False), or None for a task with no
    # planned day.
    start_at: datetime | None
    timed: bool
    done: bool


class NotificationOut(BaseModel):
    """A delivered reminder: sent, not dismissed. Unread while read_at is null."""

    id: int  # the reminder's id: PATCH /api/reminders/{id} reads or dismisses it
    remind_at: datetime
    sent_at: datetime
    read_at: datetime | None
    offset_minutes: int | None
    target: NotificationTarget


class ReadAllOut(BaseModel):
    updated: int
