"""Opportunity request and response contracts."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.amount import AmountGroup
from app.domain.close_date import ExpectedCloseGroup
from app.domain.opportunity import OpportunityStatus, StageCode


def _strip_name(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("商机名称不能为空")
    return stripped


class OpportunityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_name(value)


class OpportunityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: OpportunityStatus | None = None
    stage_code: StageCode | None = None
    amount_group: AmountGroup | None = None
    expected_close_group: ExpectedCloseGroup | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return None if value is None else _strip_name(value)

    @model_validator(mode="after")
    def _validate_update(self) -> "OpportunityUpdate":
        changed = set(self.model_fields_set) - {"base_version"}
        if not changed:
            raise ValueError("没有需要更新的字段")
        for field_name in ("name", "status", "stage_code"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} 不能为空")
        return self


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    name: str
    owner_user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    stage_code: str
    status: str
    amount_mode: str
    amount_value: Decimal | None
    amount_min_value: Decimal | None
    amount_max_value: Decimal | None
    amount_currency: str | None
    amount_is_estimate: bool | None
    expected_close_start: date | None
    expected_close_end: date | None
    expected_close_precision: str
    version: int


class OpportunityUpdateResult(BaseModel):
    opportunity: OpportunityOut
    changed_groups: list[str]


class StageEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_stage: str | None
    to_stage: str
    changed_by: uuid.UUID | None
    changed_at: datetime
    source_visit_id: uuid.UUID | None
    change_reason: str | None
