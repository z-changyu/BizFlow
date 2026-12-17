"""Follow-up task request and response contracts."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.enums import TaskPriority, TaskStatus


def _strip_title(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("任务标题不能为空")
    return stripped


def _require_timezone(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("时间必须包含时区")
    return value


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    assignee_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    visit_id: uuid.UUID | None = None
    due_at: datetime | None = None
    priority: TaskPriority = TaskPriority.NORMAL

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        return _strip_title(value)

    @field_validator("due_at")
    @classmethod
    def _validate_due_at(cls, value: datetime | None) -> datetime | None:
        return None if value is None else _require_timezone(value)


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_at: datetime | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str | None) -> str | None:
        return None if value is None else _strip_title(value)

    @field_validator("due_at")
    @classmethod
    def _validate_due_at(cls, value: datetime | None) -> datetime | None:
        return None if value is None else _require_timezone(value)

    @model_validator(mode="after")
    def _validate_update(self) -> "TaskUpdate":
        if not self.model_fields_set:
            raise ValueError("没有需要更新的字段")
        for field_name in ("title", "status", "priority"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为空")
        return self


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    opportunity_id: uuid.UUID | None
    visit_id: uuid.UUID | None
    assignee_id: uuid.UUID | None
    created_by: uuid.UUID | None
    due_at: datetime | None
    title: str
    status: str
    priority: str
