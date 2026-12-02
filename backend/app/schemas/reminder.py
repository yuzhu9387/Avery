from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.reminder import Channel

# Four weeks. Nobody wants a reminder further ahead of a thing than that, and a
# bound keeps a typo (minutes for hours) from producing a reminder months early.
MAX_OFFSET_MINUTES = 4 * 7 * 24 * 60


class ReminderCreate(BaseModel):
    """Exactly one target (task_id or event_id) and exactly one time: an absolute
    `remind_at`, or `offset_minutes` before the target's start."""

    task_id: int | None = None
    event_id: int | None = None
    remind_at: datetime | None = None
    offset_minutes: int | None = Field(default=None, ge=0, le=MAX_OFFSET_MINUTES)
    channel: Channel = Channel.INAPP

    @model_validator(mode="after")
    def check(self) -> "ReminderCreate":
        if (self.task_id is None) == (self.event_id is None):
            raise ValueError("give exactly one of task_id or event_id")
        if (self.remind_at is None) == (self.offset_minutes is None):
            raise ValueError("give exactly one of remind_at or offset_minutes")
        return self


class ReminderUpdate(BaseModel):
    """`remind_at` makes the reminder absolute; `offset_minutes` makes it relative
    to its target (and recomputes `remind_at`). They are mutually exclusive.
    `read` sets or clears `read_at`."""

    remind_at: datetime | None = None
    offset_minutes: int | None = Field(default=None, ge=0, le=MAX_OFFSET_MINUTES)
    channel: Channel | None = None
    dismissed_at: datetime | None = None
    read: bool | None = None

    # `dismissed_at` is omitted deliberately: that column is nullable, and setting
    # it back to null is how a client un-dismisses a reminder.
    @field_validator("remind_at", "offset_minutes", "channel", "read")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value

    @model_validator(mode="after")
    def check(self) -> "ReminderUpdate":
        if "remind_at" in self.model_fields_set and "offset_minutes" in self.model_fields_set:
            raise ValueError("remind_at and offset_minutes are mutually exclusive")
        return self


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int | None
    event_id: int | None
    remind_at: datetime
    offset_minutes: int | None
    channel: Channel
    sent_at: datetime | None
    read_at: datetime | None
    dismissed_at: datetime | None
