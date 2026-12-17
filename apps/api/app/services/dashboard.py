"""Scoped dashboard aggregations for business and HR views."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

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

# Range amounts use the midpoint, and dividing by 2 makes PostgreSQL widen the
# scale to 18 decimals. Round in SQL so every aggregate built on this
# expression carries a money-precision value.
AMOUNT_EXPR = func.round(
    case(
        (Opportunity.amount_mode == "single", Opportunity.amount_value),
        (
            Opportunity.amount_mode == "range",
            (Opportunity.amount_min_value + Opportunity.amount_max_value) / 2,
        ),
        else_=None,
    ),
    2,
)
SUPPRESS_MIN_EVENTS = 3

AMOUNT_QUANT = Decimal("0.01")


def money(value: Decimal | None) -> Decimal | None:
    """Normalise an aggregate to 2 decimals; None stays None."""
    if value is None:
        return None
    return Decimal(value).quantize(AMOUNT_QUANT, rounding=ROUND_HALF_UP)


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


def _narrow(
    stmt,
    *,
    owner_column,
    team_column,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
):
    """Apply the drill-down filters on top of the RBAC scope predicate."""
    if team_id is not None:
        stmt = stmt.where(team_column == team_id)
    if owner_id is not None:
        stmt = stmt.where(owner_column == owner_id)
    return stmt


def _range(days: int, *, as_of: datetime) -> tuple[date, date, datetime]:
    end = as_of.date()
    start = end - timedelta(days=days - 1)
    start_dt = datetime.combine(start, time.min, tzinfo=UTC)
    return start, end, start_dt


def _rate(numerator: int, denominator: int) -> float | None:
    """Rate is undefined without a denominator; never report a fake 0.0."""
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


async def business_metrics(
    db: AsyncSession,
    principal: Principal,
    days: int,
    *,
    team_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    as_of: datetime | None = None,
) -> DashboardMetrics:
    """Business dashboard for a window ending at ``as_of``.

    ``as_of`` pins every time-dependent comparison (window end, overdue tasks
    and open-ended stage dwell) so the same input always yields the same
    snapshot. It defaults to now.
    """
    resolved_as_of = as_of or datetime.now(UTC)
    start_date, end_date, start_dt = _range(days, as_of=resolved_as_of)

    trend_rows = (
        await db.execute(
            _narrow(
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
                ),
                owner_column=Visit.owner_user_id,
                team_column=Visit.team_id,
                team_id=team_id,
                owner_id=owner_id,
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
            _narrow(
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
                ),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                team_id=team_id,
                owner_id=owner_id,
            )
        )
    ).all()
    stage_distribution = [
        StageMetric(
            stage_code=row.stage_code,
            count=int(row.stage_count),
            amount_total=money(row.amount_total),
            amount_known_count=int(row.amount_known),
            amount_unknown_count=int(row.stage_count) - int(row.amount_known),
        )
        for row in stage_rows
    ]
    total_count = sum(item.count for item in stage_distribution)
    total_known = sum(item.amount_known_count for item in stage_distribution)
    total_amount = money(
        sum(
            (item.amount_total or Decimal("0") for item in stage_distribution),
            Decimal("0"),
        )
    )

    task_stmt = _narrow(
        _scoped(
            select(func.count())
            .select_from(FollowupTask)
            .join(User, User.id == FollowupTask.assignee_id),
            owner_column=FollowupTask.assignee_id,
            team_column=User.team_id,
            principal=principal,
        ),
        owner_column=FollowupTask.assignee_id,
        team_column=User.team_id,
        team_id=team_id,
        owner_id=owner_id,
    )
    open_count = await db.scalar(
        task_stmt.where(FollowupTask.status == "open")
    )
    overdue_count = await db.scalar(
        task_stmt.where(
            FollowupTask.status == "open",
            FollowupTask.due_at < resolved_as_of,
        )
    )
    completed_count = await db.scalar(
        task_stmt.where(
            FollowupTask.status == "done",
            FollowupTask.updated_at >= start_dt,
        )
    )

    dwell = await _stage_dwell(
        db,
        principal,
        team_id=team_id,
        owner_id=owner_id,
        as_of=resolved_as_of,
    )
    teams = (
        []
        if owner_id is not None
        else await _team_metrics(
            db, principal, team_id=team_id, as_of=resolved_as_of
        )
    )

    return DashboardMetrics(
        days=days,
        start_date=start_date,
        end_date=end_date,
        as_of=resolved_as_of,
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
    db: AsyncSession,
    principal: Principal,
    *,
    team_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    as_of: datetime,
) -> list[StageDwell]:
    opportunities = (
        await db.execute(
            _narrow(
                _scoped(
                    select(
                        Opportunity.id,
                        Opportunity.stage_code,
                        Opportunity.created_at,
                    ).where(Opportunity.deleted_at.is_(None)),
                    owner_column=Opportunity.owner_user_id,
                    team_column=Opportunity.team_id,
                    principal=principal,
                ),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                team_id=team_id,
                owner_id=owner_id,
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

    now = as_of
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
    db: AsyncSession,
    principal: Principal,
    *,
    team_id: uuid.UUID | None = None,
    as_of: datetime,
) -> list[TeamMetric]:
    """Team aggregates from four grouped queries instead of one set per team."""
    if ScopeType(principal.scope_type) is ScopeType.OWN:
        return []
    team_stmt = select(Team.id, Team.name).order_by(Team.name)
    if team_id is not None:
        team_stmt = team_stmt.where(Team.id == team_id)
    teams = (await db.execute(team_stmt)).all()

    member_rows = (
        await db.execute(
            select(User.team_id, func.count())
            .where(User.status == "active")
            .group_by(User.team_id)
        )
    ).all()
    member_by_team = {row[0]: int(row[1]) for row in member_rows}

    visit_rows = (
        await db.execute(
            _scoped(
                select(Visit.team_id, func.count())
                .where(Visit.deleted_at.is_(None))
                .group_by(Visit.team_id),
                owner_column=Visit.owner_user_id,
                team_column=Visit.team_id,
                principal=principal,
            )
        )
    ).all()
    visit_by_team = {row[0]: int(row[1]) for row in visit_rows}

    opportunity_rows = (
        await db.execute(
            _scoped(
                select(
                    Opportunity.team_id,
                    func.count(),
                    func.sum(AMOUNT_EXPR),
                )
                .where(Opportunity.deleted_at.is_(None))
                .group_by(Opportunity.team_id),
                owner_column=Opportunity.owner_user_id,
                team_column=Opportunity.team_id,
                principal=principal,
            )
        )
    ).all()
    opportunity_by_team = {
        row[0]: (int(row[1]), row[2]) for row in opportunity_rows
    }

    overdue_rows = (
        await db.execute(
            _scoped(
                select(User.team_id, func.count())
                .select_from(FollowupTask)
                .join(User, User.id == FollowupTask.assignee_id)
                .where(
                    FollowupTask.status == "open",
                    FollowupTask.due_at < as_of,
                )
                .group_by(User.team_id),
                owner_column=FollowupTask.assignee_id,
                team_column=User.team_id,
                principal=principal,
            )
        )
    ).all()
    overdue_by_team = {row[0]: int(row[1]) for row in overdue_rows}

    rows: list[TeamMetric] = []
    for team in teams:
        opportunity_count, amount_total = opportunity_by_team.get(
            team.id, (0, None)
        )
        rows.append(
            TeamMetric(
                team_id=team.id,
                team_name=team.name,
                member_count=member_by_team.get(team.id, 0),
                visit_count=visit_by_team.get(team.id, 0),
                opportunity_count=opportunity_count,
                amount_total=money(amount_total),
                overdue_task_count=overdue_by_team.get(team.id, 0),
            )
        )
    return rows


async def hr_dashboard(
    db: AsyncSession, principal: Principal, days: int
) -> HrDashboard:
    start_date, end_date, start_dt = _range(days, as_of=datetime.now(UTC))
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
