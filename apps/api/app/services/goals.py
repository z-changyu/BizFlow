"""Goal achievement, time progress and period-over-period comparison.

Every metric is computed over one explicit period so the achievement rate, the
time progress and the prior-period comparison share a single denominator.
Missing data is never coerced to zero: an unknown amount stays ``None`` and is
reported through ``known_count`` / ``unknown_count``.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import MetricTarget, Opportunity, Team, User, Visit
from app.schemas.dashboard import (
    GoalDashboard,
    GoalMetric,
    GoalPeriod,
    GoalScope,
    GoalTargetMetricOption,
    GoalTargetOptions,
    GoalTargetScopeOption,
)
from app.security.principal import Principal
from app.security.scope import build_scope_filter
from app.services.dashboard import AMOUNT_EXPR, money

DEFINITION_VERSION = "goals-v1"


@dataclass(frozen=True)
class MetricDefinition:
    key: str
    label: str
    unit: str
    formula: str
    source: str


METRIC_DEFINITIONS: tuple[MetricDefinition, ...] = (
    MetricDefinition(
        key="visit_count",
        label="已完成拜访",
        unit="次",
        formula="周期内状态为「已完成」的拜访条数",
        source="visits（status=completed，visit_at 落在周期内）",
    ),
    MetricDefinition(
        key="opportunity_created",
        label="新建商机",
        unit="个",
        formula="周期内创建的商机条数",
        source="opportunities（created_at 落在周期内）",
    ),
    MetricDefinition(
        key="won_amount",
        label="赢单金额",
        unit="元",
        formula="周期内状态为「赢单」的商机金额合计；区间金额取中值",
        source="opportunities（status=won，updated_at 落在周期内）",
    ),
)

METRIC_BY_KEY = {item.key: item for item in METRIC_DEFINITIONS}


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


def _day_start(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=UTC)


def _day_end_exclusive(value: date) -> datetime:
    return datetime.combine(value + timedelta(days=1), time.min, tzinfo=UTC)


def default_period(today: date) -> tuple[date, date]:
    """Current calendar month, inclusive on both ends."""
    start = today.replace(day=1)
    if start.month == 12:
        next_month = start.replace(year=start.year + 1, month=1)
    else:
        next_month = start.replace(month=start.month + 1)
    return start, next_month - timedelta(days=1)


def resolve_period(
    today: date,
    period_start: date | None,
    period_end: date | None,
) -> GoalPeriod:
    if period_start is None or period_end is None:
        start, end = default_period(today)
    else:
        start, end = period_start, period_end
    if end < start:
        start, end = end, start
    days = (end - start).days + 1
    elapsed = min(days, max(0, (today - start).days + 1))
    prior_end = start - timedelta(days=1)
    prior_start = prior_end - timedelta(days=days - 1)
    return GoalPeriod(
        start_date=start,
        end_date=end,
        days=days,
        elapsed_days=elapsed,
        time_progress=round(elapsed / days * 100, 1),
        prior_start_date=prior_start,
        prior_end_date=prior_end,
    )


def _status(
    current: Decimal | None, target: Decimal | None, time_progress: float
) -> tuple[str, str]:
    if target is None or target <= 0 or current is None:
        return "neutral", "暂无可比目标"
    if float(current) / float(target) * 100 >= time_progress:
        return "good", "进展良好"
    return "slow", "进度偏慢"


def _yoy(current: Decimal | None, prior: Decimal | None) -> float | None:
    if current is None or prior is None or prior == 0:
        return None
    return round(float(current - prior) / float(prior), 4)


async def _visit_count(
    db: AsyncSession,
    principal: Principal,
    *,
    start: date,
    end: date,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> tuple[Decimal | None, int, int]:
    stmt = (
        select(func.count())
        .select_from(Visit)
        .where(
            Visit.deleted_at.is_(None),
            Visit.status == "completed",
            Visit.visit_at >= _day_start(start),
            Visit.visit_at < _day_end_exclusive(end),
        )
    )
    if team_id is not None:
        stmt = stmt.where(Visit.team_id == team_id)
    if owner_id is not None:
        stmt = stmt.where(Visit.owner_user_id == owner_id)
    stmt = _scoped(
        stmt,
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    total = int(await db.scalar(stmt) or 0)
    return Decimal(total), total, 0


async def _opportunity_created(
    db: AsyncSession,
    principal: Principal,
    *,
    start: date,
    end: date,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> tuple[Decimal | None, int, int]:
    stmt = (
        select(func.count())
        .select_from(Opportunity)
        .where(
            Opportunity.deleted_at.is_(None),
            Opportunity.created_at >= _day_start(start),
            Opportunity.created_at < _day_end_exclusive(end),
        )
    )
    if team_id is not None:
        stmt = stmt.where(Opportunity.team_id == team_id)
    if owner_id is not None:
        stmt = stmt.where(Opportunity.owner_user_id == owner_id)
    stmt = _scoped(
        stmt,
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    total = int(await db.scalar(stmt) or 0)
    return Decimal(total), total, 0


async def _won_amount(
    db: AsyncSession,
    principal: Principal,
    *,
    start: date,
    end: date,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> tuple[Decimal | None, int, int]:
    stmt = select(
        func.sum(AMOUNT_EXPR).label("amount_total"),
        func.count().label("row_count"),
        func.count(AMOUNT_EXPR).label("known_count"),
    ).where(
        Opportunity.deleted_at.is_(None),
        Opportunity.status == "won",
        Opportunity.updated_at >= _day_start(start),
        Opportunity.updated_at < _day_end_exclusive(end),
    )
    if team_id is not None:
        stmt = stmt.where(Opportunity.team_id == team_id)
    if owner_id is not None:
        stmt = stmt.where(Opportunity.owner_user_id == owner_id)
    stmt = _scoped(
        stmt,
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    row = (await db.execute(stmt)).one()
    row_count = int(row.row_count or 0)
    known = int(row.known_count or 0)
    unknown = row_count - known
    if known == 0 or row.amount_total is None:
        return None, known, unknown
    return money(row.amount_total), known, unknown


async def _metric_value(
    db: AsyncSession,
    principal: Principal,
    *,
    metric_key: str,
    start: date,
    end: date,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> tuple[Decimal | None, int, int]:
    if metric_key == "visit_count":
        return await _visit_count(
            db,
            principal,
            start=start,
            end=end,
            team_id=team_id,
            owner_id=owner_id,
        )
    if metric_key == "opportunity_created":
        return await _opportunity_created(
            db,
            principal,
            start=start,
            end=end,
            team_id=team_id,
            owner_id=owner_id,
        )
    if metric_key == "won_amount":
        return await _won_amount(
            db,
            principal,
            start=start,
            end=end,
            team_id=team_id,
            owner_id=owner_id,
        )
    raise ValueError(f"unknown metric_key: {metric_key}")


async def _target_for(
    db: AsyncSession,
    *,
    metric_key: str,
    period: GoalPeriod,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> MetricTarget | None:
    stmt = select(MetricTarget).where(
        MetricTarget.metric_key == metric_key,
        MetricTarget.period_start == period.start_date,
        MetricTarget.period_end == period.end_date,
    )
    if owner_id is not None:
        stmt = stmt.where(
            MetricTarget.scope_type == "owner",
            MetricTarget.owner_user_id == owner_id,
        )
    elif team_id is not None:
        stmt = stmt.where(
            MetricTarget.scope_type == "team",
            MetricTarget.team_id == team_id,
        )
    else:
        stmt = stmt.where(MetricTarget.scope_type == "global")
    stmt = stmt.order_by(MetricTarget.updated_at.desc()).limit(1)
    return (await db.execute(stmt)).scalars().first()


async def _scope_names(
    db: AsyncSession,
    team_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> GoalScope:
    team_name = None
    owner_name = None
    if team_id is not None:
        team_name = await db.scalar(select(Team.name).where(Team.id == team_id))
    if owner_id is not None:
        owner_name = await db.scalar(select(User.name).where(User.id == owner_id))
    return GoalScope(
        team_id=team_id,
        team_name=team_name,
        owner_id=owner_id,
        owner_name=owner_name,
    )


async def goals(
    db: AsyncSession,
    principal: Principal,
    *,
    team_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
) -> GoalDashboard:
    today = datetime.now(UTC).date()
    period = resolve_period(today, period_start, period_end)
    scope = await _scope_names(db, team_id, owner_id)
    metrics: list[GoalMetric] = []
    for definition in METRIC_DEFINITIONS:
        current, known, unknown = await _metric_value(
            db,
            principal,
            metric_key=definition.key,
            start=period.start_date,
            end=period.end_date,
            team_id=team_id,
            owner_id=owner_id,
        )
        prior, _prior_known, _prior_unknown = await _metric_value(
            db,
            principal,
            metric_key=definition.key,
            start=period.prior_start_date,
            end=period.prior_end_date,
            team_id=team_id,
            owner_id=owner_id,
        )
        target = await _target_for(
            db,
            metric_key=definition.key,
            period=period,
            team_id=team_id,
            owner_id=owner_id,
        )
        target_value = target.target_value if target is not None else None
        achievement = None
        if target_value is not None and target_value > 0 and current is not None:
            achievement = round(float(current) / float(target_value) * 100, 1)
        state, state_text = _status(current, target_value, period.time_progress)
        metrics.append(
            GoalMetric(
                metric_key=definition.key,
                label=definition.label,
                unit=target.unit if target is not None else definition.unit,
                current_value=current,
                target_value=target_value,
                target_scope=target.scope_type if target is not None else None,
                achievement_rate=achievement,
                time_progress=period.time_progress,
                status=state,
                status_text=state_text,
                prior_value=prior,
                yoy_rate=_yoy(current, prior),
                known_count=known,
                unknown_count=unknown,
                incomplete=unknown > 0,
                formula=definition.formula,
                source=definition.source,
            )
        )
    return GoalDashboard(
        definition_version=DEFINITION_VERSION,
        generated_at=datetime.now(UTC),
        currency=settings.llm_cost_currency,
        scope=scope,
        period=period,
        metrics=metrics,
    )


async def upsert_target(
    db: AsyncSession,
    principal: Principal,
    *,
    metric_key: str,
    scope_type: str,
    team_id: uuid.UUID | None,
    owner_user_id: uuid.UUID | None,
    period_start: date,
    period_end: date,
    target_value: Decimal,
    unit: str | None,
    notes: str | None,
) -> MetricTarget:
    if metric_key not in METRIC_BY_KEY:
        raise ValueError(f"unknown metric_key: {metric_key}")
    if scope_type not in {"global", "team", "owner"}:
        raise ValueError("scope_type 必须是 global / team / owner")
    if scope_type == "team" and team_id is None:
        raise ValueError("team 目标必须提供 team_id")
    if scope_type == "owner" and owner_user_id is None:
        raise ValueError("owner 目标必须提供 owner_user_id")
    if period_end < period_start:
        raise ValueError("period_end 不能早于 period_start")

    stmt = select(MetricTarget).where(
        MetricTarget.metric_key == metric_key,
        MetricTarget.scope_type == scope_type,
        MetricTarget.period_start == period_start,
        MetricTarget.period_end == period_end,
    )
    if scope_type == "team":
        stmt = stmt.where(MetricTarget.team_id == team_id)
    elif scope_type == "owner":
        stmt = stmt.where(MetricTarget.owner_user_id == owner_user_id)
    row = (await db.execute(stmt)).scalars().first()
    resolved_unit = unit or METRIC_BY_KEY[metric_key].unit
    if row is None:
        row = MetricTarget(
            metric_key=metric_key,
            scope_type=scope_type,
            team_id=team_id if scope_type == "team" else None,
            owner_user_id=owner_user_id if scope_type == "owner" else None,
            period_start=period_start,
            period_end=period_end,
            target_value=target_value,
            unit=resolved_unit,
            notes=notes,
            created_by=principal.user.id,
        )
        db.add(row)
    else:
        row.target_value = target_value
        row.unit = resolved_unit
        row.notes = notes
    await db.flush()
    return row


async def list_targets(
    db: AsyncSession,
    *,
    metric_key: str | None = None,
    limit: int = 100,
) -> list[MetricTarget]:
    stmt = select(MetricTarget).order_by(
        MetricTarget.period_start.desc(), MetricTarget.metric_key
    )
    if metric_key:
        stmt = stmt.where(MetricTarget.metric_key == metric_key)
    return list((await db.execute(stmt.limit(limit))).scalars().all())


async def target_options(
    db: AsyncSession, principal: Principal
) -> GoalTargetOptions:
    """Metrics plus the teams and owners the caller may write targets for."""
    team_stmt = select(Team.id, Team.name).order_by(Team.name, Team.id)
    team_stmt = _scoped(
        team_stmt,
        owner_column=Team.manager_user_id,
        team_column=Team.id,
        principal=principal,
    )
    team_rows = (await db.execute(team_stmt)).all()

    owner_stmt = (
        select(User.id, User.name, User.team_id)
        .where(User.status == "active")
        .order_by(User.name, User.id)
    )
    owner_stmt = _scoped(
        owner_stmt,
        owner_column=User.id,
        team_column=User.team_id,
        principal=principal,
    )
    owner_rows = (await db.execute(owner_stmt)).all()

    return GoalTargetOptions(
        metrics=[
            GoalTargetMetricOption(
                key=definition.key,
                label=definition.label,
                unit=definition.unit,
                formula=definition.formula,
                source=definition.source,
            )
            for definition in METRIC_DEFINITIONS
        ],
        teams=[
            GoalTargetScopeOption(id=row.id, name=row.name) for row in team_rows
        ],
        owners=[
            GoalTargetScopeOption(
                id=row.id, name=row.name, team_id=row.team_id
            )
            for row in owner_rows
        ],
    )
