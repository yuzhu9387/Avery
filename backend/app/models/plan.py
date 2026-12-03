from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text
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


class CheckinKind(StrEnum):
    LOG = "log"
    REVIEW = "review"


class CheckinDecision(StrEnum):
    CONTINUE = "continue"
    ADJUST = "adjust"
    DROP = "drop"


class Plan(Base):
    """A goal carried from a draft, through execution, to an accomplishment.

    Its tasks are ordinary tasks (`Task.plan_id`): what was planned and what
    happened live on the same row, so nothing is copied or kept in step.

    `goals`, `criteria` and `phases` are small JSON lists edited as a whole,
    like `Rule.groups`. Their entries carry server-generated ids so a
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
    # [{id, text, level: 1 | 2 | 3}] in display order.
    goals: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # [{id, text, result: None | "met" | "missed", actual}]
    criteria: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    # [{id, name, theme, start_date, end_date}] — dates as "YYYY-MM-DD".
    phases: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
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
    """An entry in the plan's check-in log, kept apart from its tasks.

    `log`: a dated record of what happened that day ("Easy run 8 km, 52:10,
    avg HR 148") — just the note. `review`: the weekly review — a note and a
    decision, with the numbers at that moment frozen in.
    """

    __tablename__ = "plan_checkins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), default=CheckinKind.REVIEW, nullable=False)
    day: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # A review's decision; always None on a log entry.
    decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # A review's numbers, computed by the server when it is made and never
    # recomputed. Empty on a log entry.
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    plan: Mapped[Plan] = relationship(back_populates="checkins")
