"""Whitelist aggregate counts for HR and business operations."""

import csv
import io
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    require_any_permission,
    require_permission,
)
from app.db.session import get_session
from app.models import (
    Customer,
    FollowupTask,
    MetricBaseline,
    MetricTarget,
    Opportunity,
    User,
    Visit,
)
from app.schemas.dashboard import (
    BaselineCreate,
    BaselineOut,
    DashboardDefinitions,
    DashboardMetrics,
    DashboardOverview,
    GoalDashboard,
    GoalTargetOptions,
    HrDashboard,
    MetricTargetCreate,
    MetricTargetOut,
    StageMetric,
    VisitEffectiveness,
    VisitFollowupTaskResult,
    VisitRepeatGroupPage,
)
from app.security.principal import CurrentUser, Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.audit import write_audit
from app.services.dashboard import business_metrics, hr_dashboard
from app.services.definitions import dashboard_definitions
from app.services.goals import goals, list_targets, target_options, upsert_target
from app.services.visit_effectiveness import (
    create_no_progress_tasks,
    visit_effectiveness,
    visit_effectiveness_groups,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
dashboard_read = require_permission(PermissionKey.DASHBOARD_READ)
dashboard_write = require_permission(PermissionKey.DASHBOARD_READ, csrf=True)
metrics_read = require_permission(PermissionKey.OPPORTUNITY_READ)
# Visit effectiveness and metric definitions are team aggregates. Business
# roles reach them with opportunity:read; HR reaches them with dashboard:read
# and the service layer hides people and customer detail for hr_ops.
effectiveness_read = require_any_permission(
    PermissionKey.OPPORTUNITY_READ, PermissionKey.DASHBOARD_READ
)
task_write = require_permission(PermissionKey.TASK_WRITE, csrf=True)
target_write = require_permission(PermissionKey.METRIC_TARGET_WRITE, csrf=True)
target_read = require_permission(PermissionKey.METRIC_TARGET_WRITE)


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


def _csv_rate(value: float | None) -> str:
    """An undefined rate stays empty in CSV instead of becoming 0.0000."""
    return "" if value is None else f"{value:.4f}"


@router.get("/overview", response_model=DashboardOverview)
async def overview(
    principal: Principal = Depends(dashboard_read),
    db: AsyncSession = Depends(get_session),
) -> DashboardOverview:
    customer_stmt = _scoped(
        select(func.count()).select_from(Customer),
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    visit_stmt = _scoped(
        select(func.count()).select_from(Visit).where(Visit.deleted_at.is_(None)),
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    opportunity_stmt = _scoped(
        select(func.count()).select_from(Opportunity),
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    task_stmt = _scoped(
        select(func.count())
        .select_from(FollowupTask)
        .join(User, User.id == FollowupTask.assignee_id),
        owner_column=FollowupTask.assignee_id,
        team_column=User.team_id,
        principal=principal,
    )

    customer_count = await db.scalar(customer_stmt)
    visit_count = await db.scalar(visit_stmt)
    opportunity_count = await db.scalar(opportunity_stmt)
    open_task_count = await db.scalar(
        task_stmt.where(FollowupTask.status == "open")
    )
    overdue_task_count = await db.scalar(
        task_stmt.where(
            FollowupTask.status == "open",
            FollowupTask.due_at < func.now(),
        )
    )
    return DashboardOverview(
        customer_count=customer_count or 0,
        visit_count=visit_count or 0,
        opportunity_count=opportunity_count or 0,
        open_task_count=open_task_count or 0,
        overdue_task_count=overdue_task_count or 0,
    )


@router.get("/metrics", response_model=DashboardMetrics)
async def metrics(
    days: int = Query(90, ge=7, le=365),
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    as_of: datetime | None = Query(None),
    principal: Principal = Depends(metrics_read),
    db: AsyncSession = Depends(get_session),
) -> DashboardMetrics:
    return await business_metrics(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        as_of=as_of,
    )


@router.get(
    "/opportunity-stage-summary",
    response_model=list[StageMetric],
)
async def opportunity_stage_summary(
    days: int = Query(90, ge=7, le=365),
    principal: Principal = Depends(metrics_read),
    db: AsyncSession = Depends(get_session),
) -> list[StageMetric]:
    metrics_result = await business_metrics(db, principal, days)
    return metrics_result.stage_distribution


@router.get("/visit-effectiveness", response_model=VisitEffectiveness)
async def visit_effectiveness_metrics(
    days: int = Query(90, ge=7, le=365),
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    industry: str | None = Query(None, max_length=80),
    principal: Principal = Depends(effectiveness_read),
    db: AsyncSession = Depends(get_session),
) -> VisitEffectiveness:
    return await visit_effectiveness(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        industry=industry,
    )


@router.get("/visit-effectiveness/groups", response_model=VisitRepeatGroupPage)
async def visit_effectiveness_group_page(
    days: int = Query(90, ge=7, le=365),
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    industry: str | None = Query(None, max_length=80),
    action: str | None = Query(None, max_length=40),
    progress: str | None = Query(None, max_length=10),
    q: str | None = Query(None, max_length=120),
    limit: int = Query(15, ge=1, le=100),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(effectiveness_read),
    db: AsyncSession = Depends(get_session),
) -> VisitRepeatGroupPage:
    return await visit_effectiveness_groups(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        industry=industry,
        action=action,
        progress=progress,
        query=q,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/visit-effectiveness/follow-up-tasks",
    response_model=VisitFollowupTaskResult,
)
async def create_visit_followup_tasks(
    days: int = Query(90, ge=7, le=365),
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    industry: str | None = Query(None, max_length=80),
    action: str | None = Query(None, max_length=40),
    principal: Principal = Depends(task_write),
    db: AsyncSession = Depends(get_session),
) -> VisitFollowupTaskResult:
    try:
        return await create_no_progress_tasks(
            db,
            principal,
            days,
            team_id=team_id,
            owner_id=owner_id,
            industry=industry,
            action=action,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("/visit-effectiveness/export")
async def export_visit_effectiveness_csv(
    days: int = Query(90, ge=7, le=365),
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    industry: str | None = Query(None, max_length=80),
    principal: Principal = Depends(metrics_read),
    db: AsyncSession = Depends(get_session),
) -> Response:
    result = await visit_effectiveness(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        industry=industry,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "customer",
            "opportunity",
            "owner",
            "team",
            "visits",
            "last_visit_at",
            "current_stage",
            "progressed",
            "progress_type",
            "no_progress_days",
            "evidence",
        ]
    )
    for group in result.repeat_groups:
        writer.writerow(
            [
                group.customer_name,
                group.opportunity_name or "",
                group.owner_name,
                group.team_name or "",
                group.visit_count,
                group.last_visit_at.isoformat(),
                group.current_stage or "",
                "yes" if group.progressed else "no",
                group.progress_type or "",
                group.no_progress_days,
                group.progress_evidence or "",
            ]
        )
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="visit_effectiveness.export",
        entity_type="dashboard",
        after_snapshot={
            "days": result.days,
            "groups": len(result.repeat_groups),
            "team_id": str(team_id) if team_id else None,
        },
    )
    await db.commit()
    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename=visit-effectiveness-{days}d.csv"
            )
        },
    )


@router.get("/hr", response_model=HrDashboard)
async def hr_metrics(
    days: int = Query(90, ge=7, le=365),
    principal: Principal = Depends(dashboard_read),
    db: AsyncSession = Depends(get_session),
) -> HrDashboard:
    return await hr_dashboard(db, principal, days)


@router.get("/hr/export")
async def export_hr_csv(
    days: int = Query(90, ge=7, le=365),
    principal: Principal = Depends(dashboard_read),
    db: AsyncSession = Depends(get_session),
) -> Response:
    dashboard = await hr_dashboard(db, principal, days)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "team",
            "members",
            "visits",
            "opportunities",
            "stage_distribution",
            "task_completion_rate",
            "overdue_rate",
        ]
    )
    for team in dashboard.teams:
        writer.writerow(
            [
                team.team_name,
                team.member_count,
                team.visit_count,
                team.opportunity_count,
                "|".join(
                    f"{stage}:{count}"
                    for stage, count in team.stage_distribution.items()
                ),
                _csv_rate(team.task_completion_rate),
                _csv_rate(team.overdue_rate),
            ]
        )
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="hr.export",
        entity_type="dashboard",
        after_snapshot={
            "days": dashboard.days,
            "team_count": len(dashboard.teams),
            "suppressed_team_count": dashboard.suppressed_team_count,
        },
    )
    await db.commit()
    return Response(
        content=buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename=hr-dashboard-{days}d.csv"
            )
        },
    )


@router.get("/baselines", response_model=list[BaselineOut])
async def list_baselines(
    metric_key: str | None = Query(None),
    limit: int = Query(100, ge=1, le=200),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[MetricBaseline]:
    stmt = (
        select(MetricBaseline)
        .order_by(MetricBaseline.collected_at.desc(), MetricBaseline.id)
        .limit(limit)
    )
    if metric_key:
        stmt = stmt.where(MetricBaseline.metric_key == metric_key)
    return list((await db.execute(stmt)).scalars().all())


@router.post("/baselines", response_model=BaselineOut, status_code=201)
async def create_baseline(
    payload: BaselineCreate,
    principal: Principal = Depends(dashboard_write),
    db: AsyncSession = Depends(get_session),
) -> MetricBaseline:
    row = MetricBaseline(
        metric_key=payload.metric_key,
        value=payload.value,
        unit=payload.unit,
        sample_size=payload.sample_size,
        notes=payload.notes,
        created_by=principal.user.id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/definitions", response_model=DashboardDefinitions)
async def definitions(
    principal: Principal = Depends(effectiveness_read),
) -> DashboardDefinitions:
    return dashboard_definitions()


@router.get("/goals", response_model=GoalDashboard)
async def goal_dashboard(
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    period_start: date | None = Query(None),
    period_end: date | None = Query(None),
    principal: Principal = Depends(metrics_read),
    db: AsyncSession = Depends(get_session),
) -> GoalDashboard:
    return await goals(
        db,
        principal,
        team_id=team_id,
        owner_id=owner_id,
        period_start=period_start,
        period_end=period_end,
    )


@router.get("/goals/targets", response_model=list[MetricTargetOut])
async def list_goal_targets(
    metric_key: str | None = Query(None, max_length=80),
    limit: int = Query(100, ge=1, le=200),
    principal: Principal = Depends(metrics_read),
    db: AsyncSession = Depends(get_session),
) -> list[MetricTarget]:
    return await list_targets(db, metric_key=metric_key, limit=limit)


@router.get("/goals/target-options", response_model=GoalTargetOptions)
async def goal_target_options(
    principal: Principal = Depends(target_read),
    db: AsyncSession = Depends(get_session),
) -> GoalTargetOptions:
    return await target_options(db, principal)


@router.post("/goals/targets", response_model=MetricTargetOut, status_code=201)
async def save_goal_target(
    payload: MetricTargetCreate,
    principal: Principal = Depends(target_write),
    db: AsyncSession = Depends(get_session),
) -> MetricTarget:
    try:
        row = await upsert_target(
            db,
            principal,
            metric_key=payload.metric_key,
            scope_type=payload.scope_type,
            team_id=payload.team_id,
            owner_user_id=payload.owner_user_id,
            period_start=payload.period_start,
            period_end=payload.period_end,
            target_value=payload.target_value,
            unit=payload.unit,
            notes=payload.notes,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="metric_target.saved",
        entity_type="dashboard",
        after_snapshot={
            "metric_key": row.metric_key,
            "scope_type": row.scope_type,
            "team_id": str(row.team_id) if row.team_id else None,
            "owner_user_id": str(row.owner_user_id) if row.owner_user_id else None,
            "period_start": row.period_start.isoformat(),
            "period_end": row.period_end.isoformat(),
            "target_value": str(row.target_value),
        },
    )
    await db.commit()
    await db.refresh(row)
    return row
