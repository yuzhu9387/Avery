from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.task import Priority, TaskStatus
from app.schemas.event import EventOut


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    tag_ids: list[int] = Field(default_factory=list)
    notes: str = ""
    status: TaskStatus = TaskStatus.TODO
    due_date: date | None = None
    est_minutes: int | None = None
    is_floating: bool = False
    priority: Priority = Priority.NORMAL
    # Place the new task right after this one instead of at the end.
    after_id: int | None = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class TaskMove(BaseModel):
    """after_id: the task that will precede the moved one; before_id: the one that follows."""

    after_id: int | None = None
    before_id: int | None = None

    @model_validator(mode="after")
    def need_a_neighbour(self):
        if self.after_id is None and self.before_id is None:
            raise ValueError("after_id or before_id is required")
        return self


class TaskUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    tag_ids: list[int] | None = None
    notes: str | None = None
    status: TaskStatus | None = None
    due_date: date | None = None
    est_minutes: int | None = None
    is_floating: bool | None = None
    priority: Priority | None = None
    # Merge semantics: null for a key clears it; top-level null is rejected below.
    custom_fields: dict[str, Any] | None = None

    # `due_date` and `est_minutes` are omitted deliberately: both columns are
    # nullable, so explicit null is how a client clears them.
    @field_validator(
        "name", "tag_ids", "notes", "status", "is_floating", "priority", "custom_fields"
    )
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    tag_ids: list[int]
    notes: str
    status: TaskStatus
    due_date: date | None
    est_minutes: int | None
    is_floating: bool
    priority: Priority
    created_at: datetime
    completed_at: datetime | None
    updated_at: datetime
    sort_order: float
    custom_fields: dict[str, Any]
    # Set for a session of a plan; managed through the plan, never here.
    plan_id: int | None = None


class TaskStats(BaseModel):
    task_id: int
    minutes_this_week: int
    minutes_this_month: int
    minutes_all_time: int
    event_count: int
    upcoming: list[EventOut]
    recent: list[EventOut]
