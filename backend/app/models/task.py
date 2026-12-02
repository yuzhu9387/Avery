from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import (
    JSON, Boolean, Index, Date, DateTime, Float, ForeignKey, Integer, String, Text, Time,
)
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
    # One row per (series, index date): generation is idempotent by construction,
    # and two extensions racing (two tabs opening a week) cannot both insert.
    __table_args__ = (
        Index("uq_tasks_repeat_occurrence", "repeat_rule_id", "repeat_index_date", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tag_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=TaskStatus.TODO, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Where the task sits on the calendar: the day it is planned for and, optionally,
    # the time it starts (it then spans est_minutes, default 30). Separate from
    # due_date, the deadline, which never decides placement.
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    planned_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    est_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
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
    # An occurrence of a repeating series (see app.models.repeat): the rule that
    # produced it and the date it was produced for. `repeat_detached` is set when it
    # was edited on its own; series edits then leave it alone.
    repeat_rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("repeat_rules.id", ondelete="SET NULL"), nullable=True, index=True
    )
    repeat_index_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    repeat_detached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The plan this task is a session of. SET NULL: deleting a plan must never
    # take a task with it.
    plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # The time a plan has for this session before it is on the calendar
    # (planned_time needs a planned date). Put on calendar copies it there.
    plan_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    # What actually happened ("21:40 · avg HR 152").
    result: Mapped[str] = mapped_column(Text, default="", nullable=False)
