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


class VisitEffectivenessSummary(BaseModel):
    completed_visits: int
    covered_customers: int
    assigned_customers: int
    coverage_rate: float
    linked_visits: int
    opportunity_coverage_rate: float
    repeat_groups: int
    progressed_groups: int
    push_rate: float
    no_progress_groups: int
    effective_visits: int
    effective_visit_rate: float
    avg_days_between_visits: float
    won_opportunities: int


class VisitPersonMetric(BaseModel):
    owner_user_id: uuid.UUID | None
    owner_name: str
    team_name: str | None
    visits: int
    covered_customers: int
    assigned_customers: int
    coverage_rate: float
    repeat_groups: int
    progressed_groups: int
    push_rate: float
    no_progress_groups: int


class VisitTeamMetric(BaseModel):
    team_id: uuid.UUID | None
    team_name: str
    visits: int
    covered_customers: int
    assigned_customers: int
    coverage_rate: float
    repeat_groups: int
    progressed_groups: int
    push_rate: float
    no_progress_groups: int


class VisitSegmentMetric(BaseModel):
    team_id: uuid.UUID | None
    team_name: str
    industry: str
    visits: int
    covered_customers: int
    repeat_groups: int
    progressed_groups: int
    push_rate: float


class VisitRepeatGroup(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    industry: str
    opportunity_id: uuid.UUID | None
    opportunity_name: str | None
    owner_user_id: uuid.UUID | None
    owner_name: str
    team_id: uuid.UUID | None
    team_name: str | None
    visit_count: int
    last_visit_at: datetime
    last_visit_id: uuid.UUID
    visit_ids: list[uuid.UUID]
    current_stage: str | None
    progressed: bool
    progress_type: str | None
    progress_at: datetime | None
    progress_evidence: str | None
    no_progress_days: int


class VisitDataQuality(BaseModel):
    visits_missing_opportunity: int
    visits_missing_purpose: int
    visits_missing_method: int
    opportunities_missing_amount: int
    opportunities_missing_close: int
    stale_opportunities: int


class VisitEffectiveness(BaseModel):
    days: int
    start_date: date
    end_date: date
    progress_window_days: int
    definition_version: str
    summary: VisitEffectivenessSummary
    people: list[VisitPersonMetric]
    teams: list[VisitTeamMetric]
    segments: list[VisitSegmentMetric]
    repeat_groups: list[VisitRepeatGroup]
    data_quality: VisitDataQuality
    suppressed_team_count: int


class VisitFollowupTaskResult(BaseModel):
    created: int
    skipped: int
    task_ids: list[uuid.UUID]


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
