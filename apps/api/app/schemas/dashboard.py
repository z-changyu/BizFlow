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
    overdue_rate: float | None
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
    as_of: datetime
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
    task_completion_rate: float | None
    overdue_rate: float | None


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
    coverage_rate: float | None
    linked_visits: int
    opportunity_coverage_rate: float | None
    repeat_groups: int
    progressed_groups: int
    push_rate: float | None
    no_progress_groups: int
    effective_visits: int
    effective_visit_rate: float | None
    avg_days_between_visits: float | None
    won_opportunities: int


class VisitPersonMetric(BaseModel):
    owner_user_id: uuid.UUID | None
    owner_name: str
    team_name: str | None
    visits: int
    covered_customers: int
    assigned_customers: int
    coverage_rate: float | None
    repeat_groups: int
    progressed_groups: int
    push_rate: float | None
    no_progress_groups: int


class VisitTeamMetric(BaseModel):
    team_id: uuid.UUID | None
    team_name: str
    visits: int
    covered_customers: int
    assigned_customers: int
    coverage_rate: float | None
    repeat_groups: int
    progressed_groups: int
    push_rate: float | None
    no_progress_groups: int


class VisitSegmentMetric(BaseModel):
    team_id: uuid.UUID | None
    team_name: str
    industry: str
    visits: int
    covered_customers: int
    repeat_groups: int
    progressed_groups: int
    push_rate: float | None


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
    action: str
    action_label: str


class VisitActionSummary(BaseModel):
    action: str
    label: str
    description: str
    group_count: int
    customer_count: int
    max_no_progress_days: int


class VisitRepeatGroupPage(BaseModel):
    items: list[VisitRepeatGroup]
    total: int
    limit: int
    offset: int
    action_summary: list[VisitActionSummary]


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
    action_summary: list[VisitActionSummary]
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


class GoalPeriod(BaseModel):
    start_date: date
    end_date: date
    days: int
    elapsed_days: int
    time_progress: float
    prior_start_date: date
    prior_end_date: date


class GoalScope(BaseModel):
    team_id: uuid.UUID | None
    team_name: str | None
    owner_id: uuid.UUID | None
    owner_name: str | None


class GoalMetric(BaseModel):
    metric_key: str
    label: str
    unit: str
    current_value: Decimal | None
    target_value: Decimal | None
    target_scope: str | None
    achievement_rate: float | None
    time_progress: float
    status: str
    status_text: str
    prior_value: Decimal | None
    yoy_rate: float | None
    known_count: int
    unknown_count: int
    incomplete: bool
    formula: str
    source: str


class GoalDashboard(BaseModel):
    definition_version: str
    generated_at: datetime
    currency: str
    scope: GoalScope
    period: GoalPeriod
    metrics: list[GoalMetric]


class MetricTargetCreate(BaseModel):
    metric_key: str
    scope_type: str
    team_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    period_start: date
    period_end: date
    target_value: Decimal
    unit: str | None = None
    notes: str | None = None


class GoalTargetMetricOption(BaseModel):
    key: str
    label: str
    unit: str
    formula: str
    source: str


class GoalTargetScopeOption(BaseModel):
    id: uuid.UUID
    name: str
    team_id: uuid.UUID | None = None


class GoalTargetOptions(BaseModel):
    """Selectable metrics and scopes for the target form.

    Scope options are already filtered by the caller's permission scope, so the
    form never offers a team or owner the caller may not write a target for.
    """

    metrics: list[GoalTargetMetricOption]
    teams: list[GoalTargetScopeOption]
    owners: list[GoalTargetScopeOption]


class MetricTargetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metric_key: str
    scope_type: str
    team_id: uuid.UUID | None
    owner_user_id: uuid.UUID | None
    period_start: date
    period_end: date
    target_value: Decimal
    unit: str
    notes: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class MetricDefinitionOut(BaseModel):
    key: str
    module: str
    label: str
    formula: str
    source: str
    exclusions: str | None = None


class DashboardDefinitions(BaseModel):
    definition_version: str
    generated_at: datetime
    currency: str
    amount_unit: str
    versions: dict[str, str]
    notes: list[str]
    items: list[MetricDefinitionOut]

