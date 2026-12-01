from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Time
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


class ItemKind(StrEnum):
    SESSION = "session"
    REST = "rest"


class CheckinDecision(StrEnum):
    CONTINUE = "continue"
    ADJUST = "adjust"
    SHIFT = "shift"
    DROP = "drop"


class Plan(Base):
    """A goal carried from a draft, through execution, to an accomplishment.

    The plan owns what was *planned* (its items). What *happened* lives where it
    always has — on Tasks and their calendar cards — and is only ever linked from
    an item, never copied here. That split is what lets a draft stay invisible to
    the calendar and lets the retrospective compare the two.

    `criteria` and `phases` are small JSON lists edited as a whole, like
    `Rule.groups`. Their entries carry server-generated ids so a grade or a
    "schedule this phase" can name one without depending on list position.
    """

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    goal: Mapped[str] = mapped_column(Text, default="", nullable=False)
    why: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=PlanStatus.DRAFT, nullable=False)
    # Set only while status is "done".
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The day it was finished; Accomplishments group by its year.
    closed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The category given to every task this plan creates.
    tag_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    default_start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    default_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # [{id, text, result: None | "met" | "missed", actual}]
    criteria: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # [{id, name, theme, start_date, end_date}] — dates as "YYYY-MM-DD".
    phases: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    retro: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # The progress numbers frozen at finish, so a closed plan stops changing as
    # days pass. Cleared by reopen.
    final: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    # Bumped explicitly by the service, not with onupdate — same reasoning as
    # Routine.updated_at: a status flip is not an edit.
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    items: Mapped[list["PlanItem"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="(PlanItem.day, PlanItem.sort_order, PlanItem.id)",
    )
    checkins: Mapped[list["PlanCheckin"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="(PlanCheckin.day.desc(), PlanCheckin.id.desc())",
    )


class PlanItem(Base):
    """One planned session on one day. Scoped through its plan — no user_id here."""

    __tablename__ = "plan_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The *planned* day. Dragging the card on the calendar does not change it;
    # only editing the item in the plan does.
    day: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(8), default=ItemKind.SESSION, nullable=False)
    label: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # What actually happened ("21:40 · avg HR 152").
    result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    skipped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Set when the item is put on the calendar. SET NULL rather than CASCADE: a
    # task disappearing must never take the plan's record of the session with it.
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    plan: Mapped[Plan] = relationship(back_populates="items")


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
