"""Visit request and response contracts."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.domain.enums import VisitMethod, VisitPurpose, VisitStatus


def _require_timezone(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("时间必须包含时区")
    return value


class VisitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: uuid.UUID
    primary_contact_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    purpose: VisitPurpose | None = None
    method: VisitMethod | None = None
    visit_at: datetime
    raw_notes: str | None = None
    status: VisitStatus = VisitStatus.PLANNED

    @field_validator("visit_at")
    @classmethod
    def _validate_visit_at(cls, value: datetime) -> datetime:
        return _require_timezone(value)


class VisitUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary_contact_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    purpose: VisitPurpose | None = None
    method: VisitMethod | None = None
    visit_at: datetime | None = None
    raw_notes: str | None = None
    status: VisitStatus | None = None

    @field_validator("visit_at")
    @classmethod
    def _validate_visit_at(cls, value: datetime | None) -> datetime | None:
        return None if value is None else _require_timezone(value)

    @model_validator(mode="after")
    def _validate_update(self) -> "VisitUpdate":
        if not self.model_fields_set:
            raise ValueError("没有需要更新的字段")
        if "visit_at" in self.model_fields_set and self.visit_at is None:
            raise ValueError("拜访时间不能为空")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("拜访状态不能为空")
        return self


class VisitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    primary_contact_id: uuid.UUID | None
    opportunity_id: uuid.UUID | None
    purpose: str | None
    method: str | None
    owner_user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    visit_at: datetime
    raw_notes: str | None
    status: str
