from datetime import date, datetime
from datetime import time as TimeOfDay
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.plan import CheckinDecision, PlanOutcome, PlanStatus


class CriterionIn(BaseModel):
    """One success criterion. `id` is sent back by a client that wants an existing
    entry to keep its identity; an entry without one is new."""

    id: str | None = None
    text: str = Field(min_length=1, max_length=500)
    result: Literal["met", "missed"] | None = None
    actual: str = ""


class PhaseIn(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=64)
    theme: str = ""
    start_date: date
    end_date: date


class GoalIn(BaseModel):
    id: str | None = None
    text: str = Field(min_length=1, max_length=300)
    level: Literal[1, 2, 3] = 1


class DayNoteIn(BaseModel):
    """A line of text on a day that is not a task — "Rest day"."""

    id: str | None = None
    day: date
    text: str = Field(min_length=1, max_length=200)


class PlanTaskIn(BaseModel):
    """A session to add to a plan. It becomes a task straight away."""

    title: str = Field(min_length=1, max_length=200)
    notes: str = ""
    day: date
    time: TimeOfDay | None = None
    minutes: int | None = Field(default=None, ge=1, le=1440)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a session needs a title")
        return value


class PlanCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    start_date: date | None = None
    end_date: date | None = None
    tag_ids: list[int] = Field(default_factory=list)
    default_start_time: TimeOfDay | None = None
    default_minutes: int | None = Field(default=None, ge=1, le=1440)
    goals: list[GoalIn] = Field(default_factory=list)
    criteria: list[CriterionIn] = Field(default_factory=list)
    phases: list[PhaseIn] = Field(default_factory=list)
    day_notes: list[DayNoteIn] = Field(default_factory=list)
    tasks: list[PlanTaskIn] = Field(default_factory=list)
    # "done" logs an accomplishment that never ran as a plan in Avery.
    status: Literal["draft", "done"] = "draft"
    outcome: PlanOutcome | None = None
    closed_on: date | None = None
    retro: str = ""

    @model_validator(mode="after")
    def check_logged_accomplishment(self) -> "PlanCreate":
        if self.status == "done":
            if self.outcome is None:
                raise ValueError("a finished plan needs an outcome")
            if self.tasks:
                raise ValueError("a logged accomplishment cannot carry tasks")
        elif self.outcome is not None:
            raise ValueError("only a finished plan has an outcome")
        return self


class PlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    tag_ids: list[int] | None = None
    default_start_time: TimeOfDay | None = None
    default_minutes: int | None = Field(default=None, ge=1, le=1440)
    goals: list[GoalIn] | None = None
    criteria: list[CriterionIn] | None = None
    phases: list[PhaseIn] | None = None
    day_notes: list[DayNoteIn] | None = None
    retro: str | None = None

    # The four date/time defaults are omitted deliberately: their columns are
    # nullable, so explicit null is how a client clears them.
    @field_validator(
        "title", "description", "tag_ids", "goals", "criteria", "phases", "day_notes", "retro"
    )
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value


class CriterionOut(BaseModel):
    id: str
    text: str
    result: Literal["met", "missed"] | None
    actual: str


class PhaseOut(BaseModel):
    id: str
    name: str
    theme: str
    start_date: date
    end_date: date


class GoalOut(BaseModel):
    id: str
    text: str
    level: Literal[1, 2, 3]


class DayNoteOut(BaseModel):
    id: str
    day: date
    text: str


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    status: PlanStatus
    outcome: PlanOutcome | None
    start_date: date | None
    end_date: date | None
    closed_on: date | None
    tag_ids: list[int]
    default_start_time: TimeOfDay | None
    default_minutes: int | None
    goals: list[GoalOut]
    criteria: list[CriterionOut]
    phases: list[PhaseOut]
    day_notes: list[DayNoteOut]
    retro: str
    final: dict | None
    created_at: datetime
    updated_at: datetime
    task_count: int
    progress: "ProgressOut"


class PlanTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = None
    day: date | None = None
    time: TimeOfDay | None = None
    minutes: int | None = Field(default=None, ge=1, le=1440)
    result: str | None = None
    skipped: bool | None = None

    # `time` and `minutes` are omitted deliberately: both columns are nullable,
    # so explicit null is how a client clears them.
    @field_validator("title", "notes", "day", "result", "skipped")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value):
        if value is not None and not value.strip():
            raise ValueError("a session needs a title")
        return value


class PlanTaskOut(BaseModel):
    """A plan session — an ordinary task — as the plan sees it."""

    id: int
    plan_id: int
    title: str
    notes: str
    # The day it sits on: its planned date once on the calendar, its due date
    # before; None if both were cleared elsewhere.
    day: date | None
    # Its planned time once on the calendar, the time the plan holds for it before.
    time: TimeOfDay | None
    minutes: int | None
    result: str
    # Has a planned date, so it shows on the calendar.
    on_calendar: bool
    state: Literal["done", "skipped", "missed", "scheduled", "planned"]
    effective_day: date | None
    effective_start: datetime | None
    effective_end: datetime | None
    completed_at: datetime | None


class CheckinIn(BaseModel):
    note: str = ""
    decision: CheckinDecision
    day: date | None = None


class CheckinUpdate(BaseModel):
    note: str | None = None
    decision: CheckinDecision | None = None

    @field_validator("note", "decision")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value


class CheckinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    day: date
    note: str
    decision: CheckinDecision
    snapshot: dict
    created_at: datetime


class PlanDetail(PlanOut):
    tasks: list[PlanTaskOut]
    checkins: list[CheckinOut]


class PhaseProgress(BaseModel):
    id: str
    done: int
    total: int


class ProgressOut(BaseModel):
    total: int
    done: int
    skipped: int
    due: int
    missed: int
    adherence: float
    health: Literal["on_track", "at_risk", "off_track"] | None
    check_in_due: bool
    phases: list[PhaseProgress]
    current_phase_id: str | None


PlanOut.model_rebuild()
PlanDetail.model_rebuild()


class ScheduleIn(BaseModel):
    # Without a list, every eligible task from today on; with one, exactly those.
    task_ids: list[int] | None = None
    default_start_time: TimeOfDay | None = None
    default_minutes: int | None = Field(default=None, ge=1, le=1440)


class CriterionGrade(BaseModel):
    id: str
    result: Literal["met", "missed"]
    actual: str = ""


class FinishIn(BaseModel):
    outcome: PlanOutcome
    criteria: list[CriterionGrade] = Field(default_factory=list)
    retro: str = ""
    closed_on: date | None = None


class DeleteOut(BaseModel):
    # Sessions that were on the calendar and came off it (archived tasks are not shown).
    off_calendar: int
    tasks_archived: int
