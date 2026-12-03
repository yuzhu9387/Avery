from datetime import date, datetime
from datetime import time as TimeOfDay
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.plan import CheckinDecision, CheckinKind, PlanOutcome, PlanStatus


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


class PlanTaskIn(BaseModel):
    """A task to add to a plan. It becomes a task straight away, on the calendar
    on its day: the day is its planned date and its due date."""

    title: str = Field(min_length=1, max_length=200)
    notes: str = ""
    day: date
    time: TimeOfDay | None = None
    minutes: int | None = Field(default=None, ge=1, le=1440)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a task needs a title")
        return value


class PlanTaskLink(BaseModel):
    """Existing to-dos to bring into a plan, or to let go of, by task id."""

    task_ids: list[int] = Field(min_length=1, max_length=500)


class PlanTaskUnlinkOut(BaseModel):
    unlinked: list[int]


class PlanCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    start_date: date | None = None
    end_date: date | None = None
    tag_ids: list[int] = Field(default_factory=list)
    goals: list[GoalIn] = Field(default_factory=list)
    criteria: list[CriterionIn] = Field(default_factory=list)
    phases: list[PhaseIn] = Field(default_factory=list)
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
    goals: list[GoalIn] | None = None
    criteria: list[CriterionIn] | None = None
    phases: list[PhaseIn] | None = None
    retro: str | None = None

    # The two dates are omitted deliberately: their columns are nullable, so
    # explicit null is how a client clears them.
    @field_validator("title", "description", "tag_ids", "goals", "criteria", "phases", "retro")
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
    goals: list[GoalOut]
    criteria: list[CriterionOut]
    phases: list[PhaseOut]
    retro: str
    final: dict | None
    created_at: datetime
    updated_at: datetime
    task_count: int
    progress: "ProgressOut"


class PlanTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = None
    # Written to the task's planned date and due date together.
    day: date | None = None
    time: TimeOfDay | None = None
    minutes: int | None = Field(default=None, ge=1, le=1440)
    skipped: bool | None = None

    # `day`, `time` and `minutes` are omitted deliberately: their columns are
    # nullable, so explicit null is how a client clears them. Clearing the day
    # clears the time too (a time needs a day).
    @field_validator("title", "notes", "skipped")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value):
        if value is not None and not value.strip():
            raise ValueError("a task needs a title")
        return value


class PlanTaskOut(BaseModel):
    """A plan task — an ordinary task — as the plan sees it."""

    id: int
    plan_id: int
    title: str
    notes: str
    # Its planned date (its due date if that was all it had); None when undated.
    day: date | None
    # Its planned time.
    time: TimeOfDay | None
    minutes: int | None
    state: Literal["done", "skipped", "missed", "planned"]
    # The slot it takes on the calendar, when it has a day and a time.
    start: datetime | None
    end: datetime | None
    completed_at: datetime | None


class CheckinIn(BaseModel):
    """A log entry (what happened that day) or a weekly review (a decision too)."""

    kind: CheckinKind = CheckinKind.REVIEW
    note: str = ""
    decision: CheckinDecision | None = None
    # Defaults to today.
    day: date | None = None

    @model_validator(mode="after")
    def fits_its_kind(self) -> "CheckinIn":
        if self.kind == CheckinKind.REVIEW and self.decision is None:
            raise ValueError("a weekly review needs a decision")
        if self.kind == CheckinKind.LOG:
            if self.decision is not None:
                raise ValueError("a log entry has no decision")
            if not self.note.strip():
                raise ValueError("a log entry needs a note")
        return self


class CheckinUpdate(BaseModel):
    note: str | None = None
    # Only a weekly review has one.
    decision: CheckinDecision | None = None
    day: date | None = None

    @field_validator("note", "decision", "day")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value


class CheckinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    kind: CheckinKind
    day: date
    note: str
    decision: CheckinDecision | None
    # A review's numbers when it was made; empty for a log entry.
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
    # Tasks that had not happened, archived (so off the calendar and the to-do list).
    tasks_archived: int
