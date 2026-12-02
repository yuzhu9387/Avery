from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Date, Index, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class EventSource(StrEnum):
    ROUTINE = "routine"
    MANUAL = "manual"
    AGENT = "agent"
    # Mirrors of events that live on an external calendar. They are real rows in
    # `events` — that is what lets them take Avery categories, join the overlap
    # layout, and count in the ratios — but the external calendar stays the owner
    # of their times and title: edits here are pushed back (see services.events),
    # and `services.external_sync` refreshes them from the provider.
    GOOGLE = "google"
    LARK = "lark"


EXTERNAL_SOURCES = frozenset({EventSource.GOOGLE, EventSource.LARK})


class Event(Base):
    __tablename__ = "events"
    # One row per (series, index date): generation is idempotent by construction,
    # and two extensions racing (two tabs opening a week) cannot both insert.
    __table_args__ = (
        Index("uq_events_repeat_occurrence", "repeat_rule_id", "repeat_index_date", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Optional: the to-do this time was spent on. A link for hour totals only —
    # tasks and events are peers, and nothing (title, notes, done state) flows
    # between them. See docs/superpowers/specs/2026-12-02-tasks-and-events-as-peers-design.md.
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    tag_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    source: Mapped[str] = mapped_column(String(16), default=EventSource.MANUAL, nullable=False)
    # The event's own completion. Never synced with a linked task's status.
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    routine_block_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Set when a routine occurrence is changed on its own (edited, moved, completed or
    # reopened). It stays a routine occurrence — same source, same block — but
    # applying a routine change leaves it exactly as the user left it.
    routine_detached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The provider's own id for a mirrored external event; NULL on native events.
    # The upsert key for sync is (user_id, source, external_id).
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Day markers (holidays, "no school") from external calendars. Excluded from
    # every time-accounting computation and drawn as a banner, not a block.
    all_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # An occurrence of a repeating series (see app.models.repeat): the rule that
    # produced it and the date it was produced for. `repeat_detached` is set when it
    # was edited on its own; series edits then leave it alone.
    repeat_rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("repeat_rules.id", ondelete="SET NULL"), nullable=True, index=True
    )
    repeat_index_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    repeat_detached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    @property
    def duration_minutes(self) -> int:
        return int((self.end_at - self.start_at).total_seconds() // 60)
