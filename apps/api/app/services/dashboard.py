"""Scoped dashboard aggregations for business and HR views."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    FollowupTask,
    Opportunity,
    OpportunityStageEvent,
    Team,
    User,
    Visit,
)
from app.schemas.dashboard import (
    DashboardMetrics,
    HrDashboard,
    HrTeamMetric,
    StageDwell,
    StageMetric,
    TaskMetrics,
    TeamMetric,
    TrendPoint,
)
from app.security.principal import Principal
from app.security.rbac import ScopeType
from app.security.scope import build_scope_filter

AMOUNT_EXPR = case(
    (Opportunity.amount_mode == "single", Opportunity.amount_value),
    (
        Opportunity.amount_mode == "range",
        (Opportunity.amount_min_value + Opportunity.amount_max_value) / 2,
    ),
    else_=None,
)
SUPPRESS_MIN_EVENTS = 3


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


def _range(days: int) -> tuple[date, date, datetime]:
    end = datetime.now(UTC).date()
    start = end - timedelta(days=days - 1)
    start_dt = datetime.combine(start, time.min, tzinfo=UTC)
    return start, end, start_dt


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 4)


async def business_metrics(
    db: AsyncSession, principal: Principal, days: int
) -> DashboardMetrics:
    start_date, end_date, start_dt = _range(days)

    trend_rows = (
        await db.execute(
            _scoped(
                select(
                    func.date_trunc("day", Visit.visit_at).label("day"),
                    func.count().label("visit_count"),
                )
                .where(
                    Visit.deleted_at.is_(None),
                    Visit.visit_at >= start_dt,
                )
                .group_by("day")
                .order_by("day"),
                owner_column=Visit.owner_user_id,
                team_column=Visit.team_id,
                principal=principal,
            )
        )
    ).all()
    trend_map = {row.day.date(): int(row.visit_count) for row in trend_rows}
    visit_trend = [
        TrendPoint(date=start_date + timedelta(days=offset), count=trend_map.get(
            start_date + timedelta(days=offset), 0
        ))
        for offset in range(days)
    ]

    stage_rows = (
        await db.execute(
            _scoped(
                select(
                    Opportunity.stage_code,
                    func.count().label("stage_count"),
                    func.sum(AMOUNT_EXPR).label("amount_total"),
                    func.count(AMOUNT_EXPR).label("amount_known"),
                )
                .where(Opportunity.deleted_at.is_(None))
                .group_by(Opportunity.stage_code)
                .order_by(Opportunity.stage_code),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                principal=principal,
            )
        )
    ).all()
    stage_distribution = [
        StageMetric(
            stage_code=row.stage_code,
            count=int(row.stage_count),
            amount_total=row.amount_total,
            amount_known_count=int(row.amount_known),
            amount_unknown_count=int(row.stage_count) - int(row.amount_known),
        )
        for row in stage_rows
    ]
    total_count = sum(item.count for item in stage_distribution)
    total_known = sum(item.amount_known_count for item in stage_distribution)
    total_amount = sum(
        (item.amount_total or Decimal("0") for item in stage_distribution),
        Decimal("0"),
    )

    task_stmt = _scoped(
        select(func.count())
        .select_from(FollowupTask)
        .join(User, User.id == FollowupTask.assignee_id),
        owner_column=FollowupTask.assignee_id,
        team_column=User.team_id,
        principal=principal,
    )
    open_count = await db.scalar(
        task_stmt.where(FollowupTask.status == "open")
    )
    overdue_count = await db.scalar(
        task_stmt.where(
            FollowupTask.status == "open",
            FollowupTask.due_at < func.now(),
        )
    )
    completed_count = await db.scalar(
        task_stmt.where(
            FollowupTask.status == "done",
            FollowupTask.updated_at >= start_dt,
        )
    )

    dwell = await _stage_dwell(db, principal)
    teams = await _team_metrics(db, principal)

    return DashboardMetrics(
        days=days,
        start_date=start_date,
        end_date=end_date,
        currency=settings.llm_cost_currency,
        amount_total=total_amount if total_known else None,
        amount_known_count=total_known,
        amount_unknown_count=total_count - total_known,
        visit_trend=visit_trend,
        stage_distribution=stage_distribution,
        stage_dwell=dwell,
        tasks=TaskMetrics(
            open_count=int(open_count or 0),
            overdue_count=int(overdue_count or 0),
            overdue_rate=_rate(int(overdue_count or 0), int(open_count or 0)),
            completed_in_range=int(completed_count or 0),
        ),
        teams=teams,
    )


async def _stage_dwell(
    db: AsyncSession, principal: Principal
) -> list[StageDwell]:
    opportunities = (
        await db.execute(
            _scoped(
                select(Opportunity.id, Opportunity.stage_code, Opportunity.created_at)
                .where(Opportunity.deleted_at.is_(None)),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                principal=principal,
            )
        )
    ).all()
    if not opportunities:
        return []
    ids = [row.id for row in opportunities]
    events = (
        await db.execute(
            select(
                OpportunityStageEvent.opportunity_id,
                OpportunityStageEvent.from_stage,
                OpportunityStageEvent.to_stage,
                OpportunityStageEvent.changed_at,
            )
            .where(OpportunityStageEvent.opportunity_id.in_(ids))
            .order_by(
                OpportunityStageEvent.opportunity_id,
                OpportunityStageEvent.changed_at,
            )
        )
    ).all()
    by_opportunity: dict[uuid.UUID, list] = {}
    for event in events:
        by_opportunity.setdefault(event.opportunity_id, []).append(event)

    now = datetime.now(UTC)
    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    for opportunity in opportunities:
        rows = by_opportunity.get(opportunity.id, [])
        if not rows:
            duration = (now - opportunity.created_at).total_seconds() / 86400
            totals[opportunity.stage_code] = (
                totals.get(opportunity.stage_code, 0.0) + max(duration, 0.0)
            )
            counts[opportunity.stage_code] = (
                counts.get(opportunity.stage_code, 0) + 1
            )
            continue
        first = rows[0]
        if first.from_stage:
            duration = (first.changed_at - opportunity.created_at).total_seconds() / 86400
            totals[first.from_stage] = (
                totals.get(first.from_stage, 0.0) + max(duration, 0.0)
            )
            counts[first.from_stage] = counts.get(first.from_stage, 0) + 1
        for index, row in enumerate(rows):
            end = rows[index + 1].changed_at if index + 1 < len(rows) else now
            duration = (end - row.changed_at).total_seconds() / 86400
            totals[row.to_stage] = (
                totals.get(row.to_stage, 0.0) + max(duration, 0.0)
            )
            counts[row.to_stage] = counts.get(row.to_stage, 0) + 1

    return [
        StageDwell(
            stage_code=stage,
            avg_days=round(totals[stage] / counts[stage], 1),
            sample_size=counts[stage],
        )
        for stage in sorted(totals)
        if counts.get(stage)
    ]


async def _team_metrics(
    db: AsyncSession, principal: Principal
) -> list[TeamMetric]:
    if ScopeType(principal.scope_type) is ScopeType.OWN:
        return []
    teams = (await db.execute(select(Team).order_by(Team.name))).scalars().all()
    rows: list[TeamMetric] = []
    for team in teams:
        member_count = await db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.team_id == team.id, User.status == "active")
        )
        visit_count = await db.scalar(
            _scoped(
                select(func.count())
                .select_from(Visit)
                .where(Visit.deleted_at.is_(None), Visit.team_id == team.id),
                owner_column=Visit.owner_user_id,
                team_column=Visit.team_id,
                principal=principal,
            )
        )
        opportunity_count = await db.scalar(
            _scoped(
                select(func.count())
                .select_from(Opportunity)
                .where(
                    Opportunity.team_id == team.id,
                    Opportunity.deleted_at.is_(None),
                ),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                principal=principal,
            )
        )
        amount_total = await db.scalar(
            _scoped(
                select(func.sum(AMOUNT_EXPR)).where(
                    Opportunity.team_id == team.id,
                    Opportunity.deleted_at.is_(None),
                ),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                principal=principal,
            )
        )
        overdue_tasks = await db.scalar(
            _scoped(
                select(func.count())
                .select_from(FollowupTask)
                .join(User, User.id == FollowupTask.assignee_id)
                .where(
                    FollowupTask.status == "open",
                    FollowupTask.due_at < func.now(),
                    User.team_id == team.id,
                ),
                owner_column=FollowupTask.assignee_id,
                team_column=User.team_id,
                principal=principal,
            )
        )
        rows.append(
            TeamMetric(
                team_id=team.id,
                team_name=team.name,
                member_count=int(member_count or 0),
                visit_count=int(visit_count or 0),
                opportunity_count=int(opportunity_count or 0),
                amount_total=amount_total,
                overdue_task_count=int(overdue_tasks or 0),
            )
        )
    return rows


async def hr_dashboard(
    db: AsyncSession, principal: Principal, days: int
) -> HrDashboard:
    start_date, end_date, start_dt = _range(days)
    teams = (await db.execute(select(Team).order_by(Team.name))).scalars().all()
    rows: list[HrTeamMetric] = []
    suppressed = 0
    for team in teams:
        member_count = await db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.team_id == team.id, User.status == "active")
        )
        visit_count = await db.scalar(
            select(func.count())
            .select_from(Visit)
            .where(
                Visit.team_id == team.id,
                Visit.deleted_at.is_(None),
                Visit.visit_at >= start_dt,
            )
        )
        opportunity_count = await db.scalar(
            select(func.count())
            .select_from(Opportunity)
            .where(
                Opportunity.team_id == team.id,
                Opportunity.deleted_at.is_(None),
            )
        )
        if int(visit_count or 0) + int(opportunity_count or 0) < SUPPRESS_MIN_EVENTS:
            suppressed += 1
            continue
        stage_rows = (
            await db.execute(
                select(Opportunity.stage_code, func.count())
                .where(
                    Opportunity.team_id == team.id,
                    Opportunity.deleted_at.is_(None),
                )
                .group_by(Opportunity.stage_code)
            )
        ).all()
        task_total = await db.scalar(
            select(func.count())
            .select_from(FollowupTask)
            .join(User, User.id == FollowupTask.assignee_id)
            .where(User.team_id == team.id)
        )
        task_done = await db.scalar(
            select(func.count())
            .select_from(FollowupTask)
            .join(User, User.id == FollowupTask.assignee_id)
            .where(
                User.team_id == team.id,
                FollowupTask.status == "done",
            )
        )
        task_overdue = await db.scalar(
            select(func.count())
            .select_from(FollowupTask)
            .join(User, User.id == FollowupTask.assignee_id)
            .where(
                User.team_id == team.id,
                FollowupTask.status == "open",
                FollowupTask.due_at < func.now(),
            )
        )
        task_open = await db.scalar(
            select(func.count())
            .select_from(FollowupTask)
            .join(User, User.id == FollowupTask.assignee_id)
            .where(
                User.team_id == team.id,
                FollowupTask.status == "open",
            )
        )
        rows.append(
            HrTeamMetric(
                team_id=team.id,
                team_name=team.name,
                member_count=int(member_count or 0),
                visit_count=int(visit_count or 0),
                opportunity_count=int(opportunity_count or 0),
                stage_distribution={
                    stage: int(count) for stage, count in stage_rows
                },
                task_completion_rate=_rate(
                    int(task_done or 0), int(task_total or 0)
                ),
                overdue_rate=_rate(
                    int(task_overdue or 0), int(task_open or 0)
                ),
            )
        )
    return HrDashboard(
        days=days,
        start_date=start_date,
        end_date=end_date,
        teams=rows,
        suppressed_team_count=suppressed,
    )
