"""Dashboard contracts for business metrics and HR aggregates."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DashboardOverview(BaseModel):
    customer_count: int
    visit_count: int
    opportunity_count: int
    open_task_count: int
    overdue_task_count: int


class TrendPoint(BaseModel):
    date: date
    count: int


class StageMetric(BaseModel):
    stage_code: str
    count: int
    amount_total: Decimal | None
    amount_known_count: int
    amount_unknown_count: int


class StageDwell(BaseModel):
    stage_code: str
    avg_days: float
    sample_size: int


class TaskMetrics(BaseModel):
    open_count: int
    overdue_count: int
    overdue_rate: float
    completed_in_range: int


class TeamMetric(BaseModel):
    team_id: uuid.UUID
    team_name: str
    member_count: int
    visit_count: int
    opportunity_count: int
    amount_total: Decimal | None
    overdue_task_count: int


class DashboardMetrics(BaseModel):
    days: int
    start_date: date
    end_date: date
    currency: str
    amount_total: Decimal | None
    amount_known_count: int
    amount_unknown_count: int
    visit_trend: list[TrendPoint]
    stage_distribution: list[StageMetric]
    stage_dwell: list[StageDwell]
    tasks: TaskMetrics
    teams: list[TeamMetric]


class HrTeamMetric(BaseModel):
    team_id: uuid.UUID
    team_name: str
    member_count: int
    visit_count: int
    opportunity_count: int
    stage_distribution: dict[str, int]
    task_completion_rate: float
    overdue_rate: float


class HrDashboard(BaseModel):
    days: int
    start_date: date
    end_date: date
    teams: list[HrTeamMetric]
    suppressed_team_count: int


class BaselineCreate(BaseModel):
    metric_key: str
    value: Decimal
    unit: str
    sample_size: int = 1
    notes: str | None = None


class BaselineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metric_key: str
    value: Decimal
    unit: str
    sample_size: int
    notes: str | None
    collected_at: datetime
    created_by: uuid.UUID | None
