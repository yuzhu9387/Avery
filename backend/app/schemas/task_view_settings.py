import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

FIELD_KEY_PATTERN = r"^(start|due|category|priority|estimate|created|completed|modified|id|cf:\d+)$"
GROUP_KEY_PATTERN = r"^(category|start|due|priority|cf:\d+)$"
SORT_KEY_PATTERN = r"^(custom|start|due|category|priority|estimate|created|completed|modified|id|cf:\d+)$"

FieldKey = Annotated[str, StringConstraints(pattern=FIELD_KEY_PATTERN)]
GroupBy = Annotated[str, StringConstraints(pattern=GROUP_KEY_PATTERN)]
SortKey = Annotated[str, StringConstraints(pattern=SORT_KEY_PATTERN)]

FilterOp = Literal[
    "is", "before", "after", "empty", "not_empty", "any_of", "none_of",
    "contains_any", "contains_none", "contains", "not_contains",
    "eq", "ne", "gt", "lt", "checked", "unchecked",
]
RelativeValue = Literal[
    "today", "tomorrow", "yesterday", "this_week", "last_week", "next_week",
    "this_month", "last_month", "next_month", "past_n_days", "next_n_days",
]
_N_VALUES = ("past_n_days", "next_n_days")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExactDate(_Strict):
    kind: Literal["exact"]
    date: dt.date


class RelativeDate(_Strict):
    kind: Literal["relative"]
    value: RelativeValue
    n: int | None = Field(default=None, ge=1, le=365)

    @model_validator(mode="after")
    def _n_rules(self) -> "RelativeDate":
        if self.value in _N_VALUES and self.n is None:
            raise ValueError(f"n is required for {self.value}")
        if self.value not in _N_VALUES and self.n is not None:
            raise ValueError(f"n is not allowed for {self.value}")
        return self


class FilterCondition(_Strict):
    field: FieldKey
    op: FilterOp
    value: Any = None

    @model_validator(mode="after")
    def _typed_date_value(self) -> "FilterCondition":
        # A value that claims to be a date (carries a "kind") must be a valid one.
        v = self.value
        if isinstance(v, dict) and "kind" in v:
            kind = v["kind"]
            if kind == "exact":
                model = ExactDate
            elif kind == "relative":
                model = RelativeDate
            else:
                raise ValueError(f"unknown date kind: {kind!r}")
            self.value = model.model_validate(v).model_dump(mode="json")
        return self


class SortSpec(_Strict):
    key: SortKey = "custom"
    dir: Literal["asc", "desc"] = "asc"


def _filters() -> list[FilterCondition]:
    return []


class ListViewSettings(_Strict):
    filters: list[FilterCondition] = Field(default_factory=_filters)
    sort: SortSpec = Field(default_factory=SortSpec)
    group_by: GroupBy = "category"
    columns: list[FieldKey] = Field(default_factory=lambda: ["start", "due"])
    collapsed_groups: list[str] = Field(default_factory=list)


class KanbanViewSettings(_Strict):
    filters: list[FilterCondition] = Field(default_factory=_filters)
    sort: SortSpec = Field(default_factory=SortSpec)
    group_by: GroupBy = "category"
    card_fields: list[FieldKey] = Field(default_factory=lambda: ["due"])


class GanttViewSettings(_Strict):
    filters: list[FilterCondition] = Field(default_factory=_filters)
    sort: SortSpec = Field(default_factory=SortSpec)
    group_by: GroupBy = "category"
    columns: list[FieldKey] = Field(default_factory=lambda: ["due"])
    color: int = Field(default=0, ge=0, lt=8)
    working_days_only: bool = False
    timeline_mode: bool = False
    scale: Literal["days", "weeks", "months"] = "days"
    table_collapsed: bool = False


class DateViewSettings(_Strict):
    filters: list[FilterCondition] = Field(default_factory=_filters)
    # The fields shown on each row; the default matches what rows showed before
    # the Date view had a choice. Older saved docs without it get this default.
    columns: list[FieldKey] = Field(default_factory=lambda: ["start", "category"])


class TaskViews(_Strict):
    list: ListViewSettings = Field(default_factory=ListViewSettings)
    kanban: KanbanViewSettings = Field(default_factory=KanbanViewSettings)
    gantt: GanttViewSettings = Field(default_factory=GanttViewSettings)
    date: DateViewSettings = Field(default_factory=DateViewSettings)


class TaskViewSettingsDoc(_Strict):
    active_view: Literal["list", "kanban", "gantt", "date"] = "list"
    status: Literal["ongoing", "completed", "all"] = "all"
    views: TaskViews = Field(default_factory=TaskViews)
