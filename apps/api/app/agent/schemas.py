"""Agent extraction and diff contracts."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.opportunity import StageCode


class Evidence(BaseModel):
    model_config = ConfigDict(extra="ignore")

    attachment_id: uuid.UUID | None = None
    locator_type: Literal[
        "page", "paragraph", "table_cell", "char_range", "image_bbox"
    ] | None = None
    locator: dict[str, Any] = Field(default_factory=dict)
    source_text: str | None = None


class RawAmount(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: Literal["unknown", "single", "range"] | None = None
    value: Decimal | None = None
    min_value: Decimal | None = None
    max_value: Decimal | None = None
    currency: str | None = None
    is_estimate: bool | None = None
    input_unit: str | None = None
    source_text: str | None = None


class RawClose(BaseModel):
    model_config = ConfigDict(extra="ignore")

    start: date | None = None
    end: date | None = None
    precision: Literal[
        "exact_day", "month", "quarter", "half_year", "year", "unknown"
    ] | None = None
    source_text: str | None = None
    anchor_date: date | None = None


class RawTask(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str
    due_at: datetime | None = None
    priority: Literal["low", "normal", "high"] = "normal"
    evidence: Evidence | None = None


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customer_name: str | None = None
    customer_evidence: Evidence | None = None
    opportunity_name: str | None = None
    opportunity_evidence: Evidence | None = None
    contact_name: str | None = None
    contact_title: str | None = None
    contact_evidence: Evidence | None = None
    stage_code: StageCode | None = None
    stage_evidence: Evidence | None = None
    amount: RawAmount | None = None
    amount_evidence: Evidence | None = None
    expected_close: RawClose | None = None
    close_evidence: Evidence | None = None
    tasks: list[RawTask] = Field(default_factory=list)
    summary: str | None = None
    warnings: list[str] = Field(default_factory=list)


class DiffField(BaseModel):
    field_group: str
    field: str
    old_value: Any | None = None
    new_value: Any | None = None
    source_text: str | None = None
    evidence: Evidence | None = None
    confidence: float = 0.0
    requires_confirmation: bool = True
    validation_errors: list[str] = Field(default_factory=list)


class DiffResult(BaseModel):
    fields: list[DiffField] = Field(default_factory=list)
    customer_candidates: list[dict[str, Any]] = Field(default_factory=list)
    opportunity_candidates: list[dict[str, Any]] = Field(default_factory=list)
    target_opportunity_id: uuid.UUID | None = None
    tasks: list[RawTask] = Field(default_factory=list)
    summary: str | None = None
    warnings: list[str] = Field(default_factory=list)
    confidence_policy_version: str = "v1"
