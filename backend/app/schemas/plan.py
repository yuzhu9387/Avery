from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.plan import CheckinDecision, ItemKind, PlanOutcome, PlanStatus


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


class ItemIn(BaseModel):
    day: date
    start_time: time | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    kind: ItemKind = ItemKind.SESSION
    label: str = Field(default="", max_length=32)
    title: str = Field(default="", max_length=200)
    detail: str = ""
    sort_order: int = 0

    @model_validator(mode="after")
    def session_needs_a_title(self) -> "ItemIn":
        # A rest day is just a marker; a session becomes a to-do and a to-do
        # needs a name.
        if self.kind == ItemKind.SESSION and not self.title.strip():
            raise ValueError("a session needs a title")
        return self


class PlanCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    goal: str = ""
    why: str = ""
    start_date: date | None = None
    end_date: date | None = None
    tag_ids: list[int] = Field(default_factory=list)
    default_start_time: time | None = None
    default_minutes: int | None = Field(default=None, ge=1, le=1440)
    criteria: list[CriterionIn] = Field(default_factory=list)
    phases: list[PhaseIn] = Field(default_factory=list)
    items: list[ItemIn] = Field(default_factory=list)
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
            if self.items:
                raise ValueError("a logged accomplishment cannot carry items")
        elif self.outcome is not None:
            raise ValueError("only a finished plan has an outcome")
        return self


class PlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    goal: str | None = None
    why: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    tag_ids: list[int] | None = None
    default_start_time: time | None = None
    default_minutes: int | None = Field(default=None, ge=1, le=1440)
    criteria: list[CriterionIn] | None = None
    phases: list[PhaseIn] | None = None
    retro: str | None = None

    # The four date/time defaults are omitted deliberately: their columns are
    # nullable, so explicit null is how a client clears them.
    @field_validator("title", "goal", "why", "tag_ids", "criteria", "phases", "retro")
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


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    goal: str
    why: str
    status: PlanStatus
    outcome: PlanOutcome | None
    start_date: date | None
    end_date: date | None
    closed_on: date | None
    tag_ids: list[int]
    default_start_time: time | None
    default_minutes: int | None
    criteria: list[CriterionOut]
    phases: list[PhaseOut]
    retro: str
    final: dict | None
    created_at: datetime
    updated_at: datetime
    item_count: int
    progress: "ProgressOut"


class ItemUpdate(BaseModel):
    day: date | None = None
    start_time: time | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    kind: ItemKind | None = None
    label: str | None = Field(default=None, max_length=32)
    title: str | None = Field(default=None, max_length=200)
    detail: str | None = None
    sort_order: int | None = None
    result: str | None = None
    skipped: bool | None = None

    # `start_time` and `duration_minutes` are omitted deliberately: both columns
    # are nullable, so explicit null is how a client clears them.
    @field_validator(
        "day", "kind", "label", "title", "detail", "sort_order", "result", "skipped"
    )
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    day: date
    start_time: time | None
    duration_minutes: int | None
    kind: ItemKind
    label: str
    title: str
    detail: str
    result: str
    skipped: bool
    sort_order: int
    task_id: int | None
    # The first calendar card of the item's live task, if any.
    event_id: int | None
    state: Literal["rest", "done", "skipped", "missed", "scheduled", "planned"]
    effective_day: date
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
    items: list[ItemOut]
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
    phase_id: str | None = None
    item_ids: list[int] | None = None
    default_start_time: time | None = None
    default_minutes: int | None = Field(default=None, ge=1, le=1440)

    @model_validator(mode="after")
    def one_scope(self) -> "ScheduleIn":
        if self.phase_id is not None and self.item_ids is not None:
            raise ValueError("give phase_id or item_ids, not both")
        return self


class ShiftIn(BaseModel):
    days: int = Field(ge=1, le=365)
    from_day: date | None = None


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
    cards_removed: int
    tasks_archived: int
