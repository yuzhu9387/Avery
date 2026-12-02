from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FieldType = Literal["text", "number", "date", "single_select", "multi_select", "checkbox"]


class FieldOptionIn(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=64)
    color: int = Field(default=0, ge=0, lt=8)
    hidden: bool = False


class FieldOptionOut(BaseModel):
    id: str
    name: str
    color: int
    hidden: bool


class TaskFieldCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    type: FieldType
    options: list[FieldOptionIn] = Field(default_factory=list)


class TaskFieldUpdate(BaseModel):
    # `type` is deliberately absent and extras are forbidden: a field's type never changes.
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=64)
    sort_order: float | None = None
    hidden: bool | None = None
    options: list[FieldOptionIn] | None = None

    @field_validator("name", "sort_order", "hidden", "options")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("field cannot be set to null")
        return value


class TaskFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: str
    options: list[FieldOptionOut]
    sort_order: float
    hidden: bool
    created_at: datetime
