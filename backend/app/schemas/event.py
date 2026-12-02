from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.event import EventSource
from app.schemas.repeat import RepeatRuleOut, RepeatSpec


class EventCreate(BaseModel):
    task_id: int | None = None
    task_name: str | None = None
    title: str | None = None
    start_at: datetime
    end_at: datetime
    tag_ids: list[int] = Field(default_factory=list)
    source: EventSource = EventSource.MANUAL
    routine_block_id: int | None = None
    notes: str = ""
    # Make this the first occurrence of a repeating series (manual/agent events only).
    repeat: RepeatSpec | None = None

    @model_validator(mode="after")
    def check(self) -> "EventCreate":
        # An event carries its own name. task_name is kept as an alias for title so
        # older callers keep working; it never mints or names a task.
        # With only a task_id, the title defaults to that task's name, copied once.
        named = (self.title or "").strip() or (self.task_name or "").strip()
        if not named and self.task_id is None:
            raise ValueError("title is required")
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class EventUpdate(BaseModel):
    title: str | None = None
    # Nullable on purpose: null unlinks the to-do this time was spent on.
    task_id: int | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    tag_ids: list[int] | None = None
    notes: str | None = None

    # Every Event column here is nullable=False, so none of them may be nulled.
    @field_validator("title", "start_at", "end_at", "tag_ids", "notes")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value

    @model_validator(mode="after")
    def check(self) -> "EventUpdate":
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class EventMove(BaseModel):
    start_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int | None
    title: str
    start_at: datetime
    end_at: datetime
    tag_ids: list[int]
    completed_at: datetime | None
    source: EventSource
    routine_block_id: int | None
    # The provider's id for a mirrored external event; the frontend uses source +
    # external_id to know a card is a mirror (colored, edits push back).
    external_id: str | None
    all_day: bool
    notes: str
    # Set on an occurrence of a repeating series; see app.models.repeat.
    repeat_rule_id: int | None = None
    repeat_index_date: date | None = None
    repeat_detached: bool = False


class EventSeriesOut(BaseModel):
    """A repeating event's other occurrences: the next 10 and the last 10."""

    rule: RepeatRuleOut | None
    upcoming: list[EventOut]
    past: list[EventOut]
