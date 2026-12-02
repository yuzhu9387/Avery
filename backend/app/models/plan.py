from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PlanStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    DONE = "done"


class PlanOutcome(StrEnum):
    ACHIEVED = "achieved"
    PARTIAL = "partial"
    MISSED = "missed"
    DROPPED = "dropped"


class CheckinDecision(StrEnum):
    CONTINUE = "continue"
    ADJUST = "adjust"
    DROP = "drop"


class Plan(Base):
    """A goal carried from a draft, through execution, to an accomplishment.

    Its sessions are ordinary tasks (`Task.plan_id`): what was planned and what
    happened live on the same row, so nothing is copied or kept in step.

    `goals`, `criteria`, `phases` and `day_notes` are small JSON lists edited as
    a whole, like `Rule.groups`. Their entries carry server-generated ids so a
    grade or an in-place edit can name one without depending on list position.
    """

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=PlanStatus.DRAFT, nullable=False)
    # Set only while status is "done".
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The day it was finished; Accomplishments group by its year.
    closed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The plan's category, carried by every task in it that is not done.
    tag_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    # What the Put-on-calendar dialog last used, for tasks with no time or length.
    default_start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    default_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # [{id, text, level: 1 | 2 | 3}] in display order.
    goals: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # [{id, text, result: None | "met" | "missed", actual}]
    criteria: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # [{id, name, theme, start_date, end_date}] — dates as "YYYY-MM-DD".
    phases: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # [{id, day: "YYYY-MM-DD", text}] — a line on a day that is not a task ("Rest day").
    day_notes: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # {"<task id>": "HH:MM:SS"}: the time of a session not yet on the calendar. A
    # task's planned_time needs a planned date, so it is held here until Put on
    # calendar moves it onto the task.
    unplaced_times: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    retro: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # The progress numbers frozen at finish, so a closed plan stops changing as
    # days pass, plus `skipped_ids` and `released_ids`: which archived tasks were
    # skipped before the finish and which the finish let go of. Cleared by reopen.
    final: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    # Bumped explicitly by the service, not with onupdate — same reasoning as
    # Routine.updated_at: a status flip is not an edit.
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    checkins: Mapped[list["PlanCheckin"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="(PlanCheckin.day.desc(), PlanCheckin.id.desc())",
    )


class PlanCheckin(Base):
    """A dated note and a decision, with the numbers at that moment frozen in."""

    __tablename__ = "plan_checkins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    # Computed by the server when the check-in is made and never recomputed.
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    plan: Mapped[Plan] = relationship(back_populates="checkins")
