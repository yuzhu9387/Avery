from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RepeatRule(Base):
    """A repeating series: which dates it produces, and what each occurrence looks like.

    Occurrences are real rows in `events` or `tasks` (by `kind`), each carrying
    `repeat_rule_id` and `repeat_index_date` (the date this rule produced it for).
    The pattern fields are read by `services.recurrence`.

    `template` is what a newly generated occurrence is built from. The spec allows
    reading it from the latest occurrence instead; storing it keeps generation a
    pure function of the rule, and every series edit ("all", "this and following",
    a rule change) rewrites it alongside the occurrences, so it never drifts.

    `reminder_offsets` is the series' default reminders (minutes before each
    occurrence starts). Stored only; reminders are wired in separately.
    """

    __tablename__ = "repeat_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # "event" or "task": which table the occurrences live in.
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    freq: Mapped[str] = mapped_column(String(8), nullable=False)
    interval: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # ISO weekdays, 1 = Monday .. 7 = Sunday; used when weekly.
    weekdays: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    month_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    until: Mapped[date | None] = mapped_column(Date, nullable=True)
    template: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    reminder_offsets: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class RepeatSkip(Base):
    """An event occurrence the user deleted: (rule, index_date) is never generated
    again. Task occurrences are archived, never deleted, so they need none — an
    archived row still occupies its slot."""

    __tablename__ = "repeat_skips"
    __table_args__ = (UniqueConstraint("repeat_rule_id", "index_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repeat_rule_id: Mapped[int] = mapped_column(
        ForeignKey("repeat_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    index_date: Mapped[date] = mapped_column(Date, nullable=False)
