"""AgentRun and AgentEvent API contracts."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel


class AgentRunOut(BaseModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    status: str
    review_status: str
    provider: str | None
    model: str | None
    prompt_version: str | None
    schema_version: str | None
    workflow_version: str | None
    confidence_policy_version: str | None
    diff: dict[str, Any] | None
    output: dict[str, Any] | None
    usage: dict[str, Any] | None
    cost: Decimal | None
    cost_currency: str | None
    created_at: datetime
    updated_at: datetime


class AgentEventOut(BaseModel):
    event_seq: int
    event_type: str
    payload: dict[str, Any] | None
    created_at: datetime


class FixtureRequest(BaseModel):
    fixture_id: str | None = None


class FixtureOut(BaseModel):
    fixture_id: str
    path: str
    event_count: int
    evidence_count: int


class ReplayRequest(BaseModel):
    fixture_id: str


class AgentUsageOut(BaseModel):
    """Aggregated LLM usage and cost across AgentRuns."""

    run_count: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int
    cost: Decimal | None
    cost_currency: str | None
