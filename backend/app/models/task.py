from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TaskStatus(StrEnum):
    TODO = "todo"
    DOING = "doing"
    DONE = "done"
    ARCHIVED = "archived"


class Priority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tag_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=TaskStatus.TODO, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    est_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_floating: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default=Priority.NORMAL, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Manual order within the user's list; reordering is a modification, so it bumps
    # updated_at like any other edit.
    sort_order: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    # Values of the user's custom fields, keyed by TaskField id (as a string).
    custom_fields: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # onupdate means every ORM write of a task row bumps this, whichever code path
    # (PATCH, card completion, archive, reorder) made it.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )
    # The plan this task is a session of. SET NULL: deleting a plan must never
    # take a task, and the minutes its cards carry, with it.
    plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # When a plan session is meant to happen, used when it is put on the calendar.
    planned_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    # What actually happened ("21:40 · avg HR 152").
    result: Mapped[str] = mapped_column(Text, default="", nullable=False)
