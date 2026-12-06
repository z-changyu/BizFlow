"""Whitelist aggregate counts for HR and business operations."""

import csv
import io
import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_permission
from app.db.session import get_session
from app.models import (
    Customer,
    FollowupTask,
    MetricBaseline,
    Opportunity,
    User,
    Visit,
)
from app.schemas.dashboard import (
    BaselineCreate,
    BaselineOut,
    DashboardMetrics,
    DashboardOverview,
    HrDashboard,
    StageMetric,
    VisitEffectiveness,
    VisitFollowupTaskResult,
)
from app.security.principal import CurrentUser, Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.audit import write_audit
from app.services.dashboard import business_metrics, hr_dashboard
from app.services.visit_effectiveness import (
    create_no_progress_tasks,
    visit_effectiveness,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
dashboard_read = require_permission(PermissionKey.DASHBOARD_READ)
dashboard_write = require_permission(PermissionKey.DASHBOARD_READ, csrf=True)
metrics_read = require_permission(PermissionKey.OPPORTUNITY_READ)
task_write = require_permission(PermissionKey.TASK_WRITE, csrf=True)


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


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
    principal: Principal = Depends(metrics_read),
    db: AsyncSession = Depends(get_session),
) -> DashboardMetrics:
    return await business_metrics(db, principal, days)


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
    principal: Principal = Depends(metrics_read),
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


@router.post(
    "/visit-effectiveness/follow-up-tasks",
    response_model=VisitFollowupTaskResult,
)
async def create_visit_followup_tasks(
    days: int = Query(90, ge=7, le=365),
    team_id: uuid.UUID | None = Query(None),
    owner_id: uuid.UUID | None = Query(None),
    industry: str | None = Query(None, max_length=80),
    principal: Principal = Depends(task_write),
    db: AsyncSession = Depends(get_session),
) -> VisitFollowupTaskResult:
    return await create_no_progress_tasks(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        industry=industry,
    )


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
                f"{team.task_completion_rate:.4f}",
                f"{team.overdue_rate:.4f}",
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
