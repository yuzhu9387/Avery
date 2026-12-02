from datetime import date, datetime, time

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
    planned_date: date | None = None
    planned_time: time | None = None

    @model_validator(mode="after")
    def time_needs_a_date(self) -> "TaskCreate":
        if self.planned_time is not None and self.planned_date is None:
            raise ValueError("planned_time needs a planned_date")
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
    planned_date: date | None = None
    planned_time: time | None = None

    # `due_date`, `est_minutes`, `planned_date` and `planned_time` are omitted
    # deliberately: those columns are nullable, so explicit null is how a client
    # clears them.
    @field_validator("name", "tag_ids", "notes", "status", "is_floating", "priority")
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
    planned_date: date | None
    planned_time: time | None
    created_at: datetime
    completed_at: datetime | None


class TaskStats(BaseModel):
    task_id: int
    minutes_this_week: int
    minutes_this_month: int
    minutes_all_time: int
    event_count: int
    upcoming: list[EventOut]
    recent: list[EventOut]
