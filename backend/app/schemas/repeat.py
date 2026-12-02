from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Freq = Literal["daily", "weekly", "monthly"]
Scope = Literal["this", "following", "all"]


class RepeatSpec(BaseModel):
    """How a series repeats. The series starts on the item's own date (an event's
    start day, a task's planned date); a weekly rule with no weekdays repeats on
    that day's weekday, a monthly rule with no month_day on that day of the month."""

    freq: Freq
    interval: int = Field(default=1, ge=1, le=366)
    # ISO weekdays, 1 = Monday .. 7 = Sunday.
    weekdays: list[int] = Field(default_factory=list)
    month_day: int | None = Field(default=None, ge=1, le=31)
    # Last day a date may be produced on (inclusive); null = never ends.
    until: date | None = None


class RepeatSet(BaseModel):
    """PUT /{events|tasks}/{id}/repeat. A spec changes (or starts) the series; null
    stops it from this occurrence on."""

    repeat: RepeatSpec | None


class RepeatRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    freq: Freq
    interval: int
    weekdays: list[int]
    month_day: int | None
    starts_on: date
    until: date | None
    reminder_offsets: list[int]


class RepeatChangeOut(BaseModel):
    rule: RepeatRuleOut | None
    # The occurrence to show now: the edited one if it survived the change, else the
    # nearest occurrence of the series (null if none is left).
    item_id: int | None


class SeriesReminderChange(BaseModel):
    """Add or remove "N minutes before" as a series default (see
    services.repeat.change_series_reminder). For one occurrence only, use the
    ordinary reminder API instead."""

    offset_minutes: int = Field(ge=0, le=40320)
    action: Literal["add", "remove"]
    scope: Literal["following", "all"] = "all"


class SeriesReminderOut(BaseModel):
    rule_id: int
    reminder_offsets: list[int]
