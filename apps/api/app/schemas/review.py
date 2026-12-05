"""Review request and response contracts."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.amount import AmountGroup
from app.domain.close_date import ExpectedCloseGroup
from app.domain.enums import TaskPriority
from app.domain.opportunity import OpportunityStatus, StageCode
from app.schemas.opportunity import OpportunityOut


class ReviewDecision(StrEnum):
    APPROVE = "approve"
    APPROVE_WITH_EDITS = "approve_with_edits"
    REJECT = "reject"
    DEFER = "defer"


def _strip_name(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        raise ValueError("商机名称不能为空")
    return stripped


class ReviewTaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None
    priority: TaskPriority = TaskPriority.NORMAL

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("任务标题不能为空")
        return stripped

    @field_validator("due_at")
    @classmethod
    def _validate_due_at(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("时间必须包含时区")
        return value


class ReviewChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: OpportunityStatus | None = None
    stage_code: StageCode | None = None
    amount_group: AmountGroup | None = None
    expected_close_group: ExpectedCloseGroup | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return _strip_name(value)

    def is_empty(self) -> bool:
        return all(
            item is None
            for item in (
                self.name,
                self.status,
                self.stage_code,
                self.amount_group,
                self.expected_close_group,
            )
        )


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ReviewDecision
    base_opportunity_version: int | None = Field(default=None, ge=1)
    opportunity_id: uuid.UUID | None = None
    changes: ReviewChanges | None = None
    tasks: list[ReviewTaskInput] = Field(default_factory=list)
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _validate_decision(self) -> "ReviewRequest":
        if self.decision in (ReviewDecision.REJECT, ReviewDecision.DEFER):
            if (self.changes is not None and not self.changes.is_empty()) or self.tasks:
                raise ValueError("拒绝或暂缓不能提交字段修改或任务")
            if self.opportunity_id is not None:
                raise ValueError("拒绝或暂缓不能指定商机")
            return self

        if self.decision is ReviewDecision.APPROVE:
            if self.changes is not None and not self.changes.is_empty():
                raise ValueError("直接确认不接受手工修改，请使用修改后确认")
            if self.tasks:
                raise ValueError("直接确认使用 Agent 建议的任务，不接受手工任务")
            return self

        has_changes = self.changes is not None and not self.changes.is_empty()
        if not has_changes and not self.tasks:
            raise ValueError("修改后确认至少需要一个字段或任务")
        return self


class ReviewResult(BaseModel):
    agent_run_id: uuid.UUID
    decision: ReviewDecision
    review_status: str
    opportunity: OpportunityOut | None = None
    opportunity_created: bool = False
    changed_groups: list[str] = Field(default_factory=list)
    task_ids: list[uuid.UUID] = Field(default_factory=list)
    replayed: bool = False
