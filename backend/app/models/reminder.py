from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Channel(StrEnum):
    INAPP = "inapp"
    LARK = "lark"
    BOTH = "both"


# Exactly one target: a reminder is about an event or about a task, never both.
ONE_TARGET_SQL = "(task_id IS NULL) <> (event_id IS NULL)"


class Reminder(Base):
    """An alert about one event or one task.

    `remind_at` is always the stored fire time. With `offset_minutes` set it is
    derived — that many minutes before the target's start — and the reminders
    service recomputes it whenever the target moves, until it has fired. Without
    it the reminder is absolute and never moves.

    Delivery is in-app: the sweep setting `sent_at` IS the delivery, and a sent,
    undismissed reminder is a notification (unread while `read_at` is NULL).
    """

    __tablename__ = "reminders"
    __table_args__ = (CheckConstraint(ONE_TARGET_SQL, name="ck_reminders_one_target"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True, index=True
    )
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE", name="fk_reminders_event_id_events"),
        nullable=True,
        index=True,
    )
    remind_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    offset_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channel: Mapped[str] = mapped_column(String(16), default=Channel.INAPP, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
