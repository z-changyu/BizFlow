"""Visit effectiveness metrics for the P7 workbench."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    Customer,
    FollowupTask,
    Opportunity,
    OpportunityHistory,
    OpportunityStageEvent,
    Team,
    User,
    Visit,
)
from app.schemas.dashboard import (
    VisitActionSummary,
    VisitDataQuality,
    VisitEffectiveness,
    VisitEffectivenessSummary,
    VisitFollowupTaskResult,
    VisitPersonMetric,
    VisitRepeatGroup,
    VisitRepeatGroupPage,
    VisitSegmentMetric,
    VisitTeamMetric,
)
from app.security.principal import Principal
from app.security.scope import build_scope_filter
from app.services.audit import write_audit

DEFINITION_VERSION = "visit-effectiveness-v1"
HR_MIN_EVENTS = 3
PROGRESS_FIELD_GROUPS = ("amount", "expected_close")
STAGE_NAMES = {
    "initial_contact": "初步接触",
    "needs_confirmed": "需求确认",
    "solution_demo": "方案演示",
    "commercial_negotiation": "商务谈判",
    "contract_signed": "合同签署",
}

# Action buckets turn "no progress" into a work list with one owner each.
ACTION_DEFINITIONS: tuple[tuple[str, str, str], ...] = (
    ("routine", "常规跟进", "无进展 ≤ 7 天"),
    ("focus", "重点跟进", "无进展 8–14 天"),
    ("push", "攻坚推进", "无进展 15–30 天"),
    ("escalate", "需上级介入", "无进展 > 30 天"),
    ("progressed", "已推进", "已有已确认进展"),
)
ACTION_BY_KEY = {key: (label, description) for key, label, description in ACTION_DEFINITIONS}

# Follow-up task idempotency keys. The action token keeps per-bucket tasks
# distinguishable; the legacy key without a token is still honoured when
# checking for existing tasks so an older task is never duplicated.
TASK_KEY_PREFIX = "visit-effectiveness"
ACTION_TOKEN_ALL = "all"


def _task_key(action_token: str, last_visit_id: uuid.UUID) -> str:
    return f"{TASK_KEY_PREFIX}:{action_token}:{last_visit_id}"


def _dedupe_keys(last_visit_id: uuid.UUID) -> list[str]:
    keys = [f"{TASK_KEY_PREFIX}:{last_visit_id}"]
    tokens = [ACTION_TOKEN_ALL, *ACTION_BY_KEY]
    keys.extend(_task_key(token, last_visit_id) for token in tokens)
    return keys


def _action_for(progressed: bool, no_progress_days: int) -> tuple[str, str]:
    if progressed:
        return "progressed", ACTION_BY_KEY["progressed"][0]
    if no_progress_days <= 7:
        return "routine", ACTION_BY_KEY["routine"][0]
    if no_progress_days <= 14:
        return "focus", ACTION_BY_KEY["focus"][0]
    if no_progress_days <= 30:
        return "push", ACTION_BY_KEY["push"][0]
    return "escalate", ACTION_BY_KEY["escalate"][0]


def _action_summary(groups: list[VisitRepeatGroup]) -> list[VisitActionSummary]:
    rows: list[VisitActionSummary] = []
    for key, label, description in ACTION_DEFINITIONS:
        subset = [item for item in groups if item.action == key]
        rows.append(
            VisitActionSummary(
                action=key,
                label=label,
                description=description,
                group_count=len(subset),
                customer_count=len({item.customer_id for item in subset}),
                max_no_progress_days=max(
                    (item.no_progress_days for item in subset), default=0
                ),
            )
        )
    return rows


def _rate(numerator: int, denominator: int) -> float | None:
    """Rate is undefined without a denominator; never report a fake 0.0."""
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def _range(days: int) -> tuple[date, date, datetime]:
    end = datetime.now(UTC).date()
    start = end - timedelta(days=days - 1)
    return start, end, datetime.combine(start, time.min, tzinfo=UTC)


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


def _stage_evidence(from_stage: str | None, to_stage: str) -> str:
    return (
        f"阶段 {STAGE_NAMES.get(from_stage or '', from_stage or '未开始')} → "
        f"{STAGE_NAMES.get(to_stage, to_stage)}"
    )


def _progress_label(field_group: str) -> str:
    return {
        "amount": "金额已确认或更新",
        "expected_close": "签约时间已确认或更新",
    }.get(field_group, "商机字段已确认")


def _build_progress_events(
    stage_rows: list[Any],
    history_rows: list[Any],
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    events: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[uuid.UUID, datetime, str, str | None]] = set()
    for row in stage_rows:
        key = (row.opportunity_id, row.changed_at, "stage", row.source_visit_id)
        if key in seen:
            continue
        seen.add(key)
        events[row.opportunity_id].append(
            {
                "type": "stage",
                "at": row.changed_at,
                "source_visit_id": row.source_visit_id,
                "evidence": _stage_evidence(row.from_stage, row.to_stage),
            }
        )
    for row in history_rows:
        key = (row.opportunity_id, row.changed_at, row.field_group, row.source_visit_id)
        if key in seen:
            continue
        seen.add(key)
        events[row.opportunity_id].append(
            {
                "type": row.field_group,
                "at": row.changed_at,
                "source_visit_id": row.source_visit_id,
                "evidence": _progress_label(row.field_group),
            }
        )
    return events


async def visit_effectiveness(
    db: AsyncSession,
    principal: Principal,
    days: int,
    *,
    team_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    industry: str | None = None,
) -> VisitEffectiveness:
    start_date, end_date, start_dt = _range(days)
    now = datetime.now(UTC)
    progress_window = settings.visit_progress_window_days

    visit_stmt = (
        select(
            Visit,
            Customer.name.label("customer_name"),
            Customer.industry.label("industry"),
            User.name.label("owner_name"),
            Team.name.label("team_name"),
            Opportunity.name.label("opportunity_name"),
            Opportunity.stage_code.label("stage_code"),
            Opportunity.status.label("opportunity_status"),
        )
        .join(Customer, Customer.id == Visit.customer_id)
        .outerjoin(
            Opportunity,
            and_(
                Opportunity.id == Visit.opportunity_id,
                Opportunity.deleted_at.is_(None),
            ),
        )
        .outerjoin(User, User.id == Visit.owner_user_id)
        .outerjoin(Team, Team.id == Visit.team_id)
        .where(
            Visit.deleted_at.is_(None),
            Visit.status == "completed",
            Visit.visit_at >= start_dt,
        )
        .order_by(Visit.visit_at.asc())
    )
    visit_stmt = _scoped(
        visit_stmt,
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    if team_id is not None:
        visit_stmt = visit_stmt.where(Visit.team_id == team_id)
    if owner_id is not None:
        visit_stmt = visit_stmt.where(Visit.owner_user_id == owner_id)
    if industry:
        visit_stmt = visit_stmt.where(Customer.industry == industry)
    rows = (await db.execute(visit_stmt)).all()

    visits: list[dict[str, Any]] = []
    for row in rows:
        visit = row[0]
        visits.append(
            {
                "visit": visit,
                "customer_name": row.customer_name,
                "industry": row.industry or "未分类",
                "owner_name": row.owner_name or "未分配",
                "team_name": row.team_name or "未分组",
                "opportunity_name": row.opportunity_name,
                "stage_code": row.stage_code,
                "opportunity_status": row.opportunity_status,
            }
        )

    assigned_stmt = (
        select(
            Customer.owner_user_id,
            Customer.team_id,
            func.count().label("customer_count"),
        )
        .where(
            Customer.deleted_at.is_(None),
            Customer.status == "active",
        )
        .group_by(Customer.owner_user_id, Customer.team_id)
    )
    assigned_stmt = _scoped(
        assigned_stmt,
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    if team_id is not None:
        assigned_stmt = assigned_stmt.where(Customer.team_id == team_id)
    if owner_id is not None:
        assigned_stmt = assigned_stmt.where(Customer.owner_user_id == owner_id)
    if industry:
        assigned_stmt = assigned_stmt.where(Customer.industry == industry)
    assigned_rows = (await db.execute(assigned_stmt)).all()
    assigned_by_owner = {
        row.owner_user_id: int(row.customer_count) for row in assigned_rows
    }
    assigned_by_team = {
        row.team_id: int(row.customer_count) for row in assigned_rows
    }
    assigned_total = sum(assigned_by_owner.values())

    opportunity_ids = {
        item["visit"].opportunity_id
        for item in visits
        if item["visit"].opportunity_id is not None
    }
    progress_by_opp: dict[uuid.UUID, list[dict[str, Any]]] = {}
    if opportunity_ids:
        stage_rows = (
            await db.execute(
                select(
                    OpportunityStageEvent.opportunity_id,
                    OpportunityStageEvent.from_stage,
                    OpportunityStageEvent.to_stage,
                    OpportunityStageEvent.changed_at,
                    OpportunityStageEvent.source_visit_id,
                ).where(
                    OpportunityStageEvent.opportunity_id.in_(opportunity_ids),
                    OpportunityStageEvent.changed_at
                    >= start_dt - timedelta(days=progress_window),
                )
            )
        ).all()
        history_rows = (
            await db.execute(
                select(
                    OpportunityHistory.opportunity_id,
                    OpportunityHistory.field_group,
                    OpportunityHistory.changed_at,
                    OpportunityHistory.source_visit_id,
                ).where(
                    OpportunityHistory.opportunity_id.in_(opportunity_ids),
                    OpportunityHistory.field_group.in_(PROGRESS_FIELD_GROUPS),
                    OpportunityHistory.changed_at
                    >= start_dt - timedelta(days=progress_window),
                )
            )
        ).all()
        progress_by_opp = _build_progress_events(
            list(stage_rows), list(history_rows)
        )

    visit_by_id = {item["visit"].id: item for item in visits}
    visits_by_opp: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for item in visits:
        if item["visit"].opportunity_id is not None:
            visits_by_opp[item["visit"].opportunity_id].append(item)

    progress_by_visit: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for opp_id, events in progress_by_opp.items():
        for event in events:
            source_id = event["source_visit_id"]
            if source_id is not None and source_id in visit_by_id:
                progress_by_visit[source_id].append(event)
                continue
            candidates = [
                item
                for item in visits_by_opp.get(opp_id, [])
                if item["visit"].visit_at
                <= event["at"]
                <= item["visit"].visit_at + timedelta(days=progress_window)
            ]
            if candidates:
                target = max(candidates, key=lambda item: item["visit"].visit_at)
                progress_by_visit[target["visit"].id].append(event)

    effective_visits = sum(
        1 for item in visits if progress_by_visit.get(item["visit"].id)
    )
    linked_visits = sum(
        1 for item in visits if item["visit"].opportunity_id is not None
    )

    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for item in visits:
        visit = item["visit"]
        groups[
            (visit.customer_id, visit.opportunity_id, visit.owner_user_id)
        ].append(item)

    repeat_groups: list[dict[str, Any]] = []
    for (customer_id, opportunity_id, owner_user_id), items in groups.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda item: item["visit"].visit_at)
        last = items[-1]
        visit_ids = [item["visit"].id for item in items]
        events = [
            event
            for visit_id in visit_ids
            for event in progress_by_visit.get(visit_id, [])
        ]
        progressed = bool(events)
        latest_event = max(events, key=lambda event: event["at"]) if events else None
        no_progress_days = (
            0 if progressed else (now - last["visit"].visit_at).days
        )
        action, action_label = _action_for(progressed, no_progress_days)
        repeat_groups.append(
            {
                "customer_id": customer_id,
                "customer_name": last["customer_name"],
                "industry": last["industry"],
                "opportunity_id": opportunity_id,
                "opportunity_name": last["opportunity_name"],
                "owner_user_id": owner_user_id,
                "owner_name": last["owner_name"],
                "team_id": last["visit"].team_id,
                "team_name": last["team_name"],
                "visit_count": len(items),
                "last_visit_at": last["visit"].visit_at,
                "last_visit_id": last["visit"].id,
                "visit_ids": visit_ids,
                "current_stage": last["stage_code"],
                "progressed": progressed,
                "progress_type": (
                    ",".join(sorted({event["type"] for event in events}))
                    if events
                    else None
                ),
                "progress_at": latest_event["at"] if latest_event else None,
                "progress_evidence": (
                    latest_event["evidence"] if latest_event else None
                ),
                "no_progress_days": no_progress_days,
                "action": action,
                "action_label": action_label,
            }
        )

    repeat_groups.sort(
        key=lambda item: (
            item["progressed"],
            -item["no_progress_days"],
            -item["visit_count"],
        )
    )
    progressed_groups = sum(1 for item in repeat_groups if item["progressed"])
    no_progress_groups = len(repeat_groups) - progressed_groups

    people: list[VisitPersonMetric] = []
    people_map: dict[uuid.UUID | None, list[dict[str, Any]]] = defaultdict(list)
    for item in visits:
        people_map[item["visit"].owner_user_id].append(item)
    for owner, items in people_map.items():
        groups_for_owner = [
            item for item in repeat_groups if item["owner_user_id"] == owner
        ]
        covered = len({item["visit"].customer_id for item in items})
        assigned = assigned_by_owner.get(owner, 0)
        people.append(
            VisitPersonMetric(
                owner_user_id=owner,
                owner_name=items[0]["owner_name"],
                team_name=items[0]["team_name"],
                visits=len(items),
                covered_customers=covered,
                assigned_customers=assigned,
                coverage_rate=_rate(covered, assigned),
                repeat_groups=len(groups_for_owner),
                progressed_groups=sum(
                    1 for item in groups_for_owner if item["progressed"]
                ),
                push_rate=_rate(
                    sum(1 for item in groups_for_owner if item["progressed"]),
                    len(groups_for_owner),
                ),
                no_progress_groups=sum(
                    1 for item in groups_for_owner if not item["progressed"]
                ),
            )
        )
    people.sort(key=lambda item: (-item.visits, item.owner_name))

    teams: list[VisitTeamMetric] = []
    teams_map: dict[uuid.UUID | None, list[dict[str, Any]]] = defaultdict(list)
    for item in visits:
        teams_map[item["visit"].team_id].append(item)
    for team, items in teams_map.items():
        groups_for_team = [
            item for item in repeat_groups if item["team_id"] == team
        ]
        covered = len({item["visit"].customer_id for item in items})
        assigned = assigned_by_team.get(team, 0)
        teams.append(
            VisitTeamMetric(
                team_id=team,
                team_name=items[0]["team_name"],
                visits=len(items),
                covered_customers=covered,
                assigned_customers=assigned,
                coverage_rate=_rate(covered, assigned),
                repeat_groups=len(groups_for_team),
                progressed_groups=sum(
                    1 for item in groups_for_team if item["progressed"]
                ),
                push_rate=_rate(
                    sum(1 for item in groups_for_team if item["progressed"]),
                    len(groups_for_team),
                ),
                no_progress_groups=sum(
                    1 for item in groups_for_team if not item["progressed"]
                ),
            )
        )
    teams.sort(key=lambda item: (-item.visits, item.team_name))

    segments_map: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for item in visits:
        segments_map[
            (
                item["visit"].team_id,
                item["team_name"],
                item["industry"],
            )
        ].append(item)
    segments: list[VisitSegmentMetric] = []
    for (segment_team_id, team_name, segment_industry), items in segments_map.items():
        groups_for_segment = [
            item
            for item in repeat_groups
            if item["team_id"] == segment_team_id
            and any(
                visit_id in item["visit_ids"]
                for visit_id in (visit["visit"].id for visit in items)
            )
        ]
        segment_progressed = sum(
            1 for item in groups_for_segment if item["progressed"]
        )
        segments.append(
            VisitSegmentMetric(
                team_id=segment_team_id,
                team_name=team_name,
                industry=segment_industry,
                visits=len(items),
                covered_customers=len(
                    {item["visit"].customer_id for item in items}
                ),
                repeat_groups=len(groups_for_segment),
                progressed_groups=segment_progressed,
                push_rate=_rate(segment_progressed, len(groups_for_segment)),
            )
        )
    segments.sort(key=lambda item: (-item.visits, item.team_name, item.industry))

    visit_days: dict[uuid.UUID, list[datetime]] = defaultdict(list)
    for item in visits:
        visit_days[item["visit"].customer_id].append(item["visit"].visit_at)
    gaps: list[float] = []
    for dates in visit_days.values():
        dates.sort()
        gaps.extend(
            (dates[index + 1] - dates[index]).total_seconds() / 86400
            for index in range(len(dates) - 1)
        )
    avg_days_between = round(sum(gaps) / len(gaps), 1) if gaps else None

    linked_opportunities = (
        (
            await db.execute(
                select(
                    Opportunity.id,
                    Opportunity.status,
                    Opportunity.amount_mode,
                    Opportunity.expected_close_precision,
                ).where(Opportunity.id.in_(opportunity_ids))
            )
        ).all()
        if opportunity_ids
        else []
    )
    last_visit_rows = (
        (
            await db.execute(
                select(
                    Visit.opportunity_id,
                    func.max(Visit.visit_at).label("last_visit_at"),
                )
                .where(
                    Visit.opportunity_id.in_(opportunity_ids),
                    Visit.deleted_at.is_(None),
                    Visit.status == "completed",
                )
                .group_by(Visit.opportunity_id)
            )
        ).all()
        if opportunity_ids
        else []
    )
    last_visit_by_opp = {
        row.opportunity_id: row.last_visit_at for row in last_visit_rows
    }
    stale_cutoff = now - timedelta(days=settings.visit_stale_days)
    data_quality = VisitDataQuality(
        visits_missing_opportunity=len(visits) - linked_visits,
        visits_missing_purpose=sum(
            1 for item in visits if not item["visit"].purpose
        ),
        visits_missing_method=sum(
            1 for item in visits if not item["visit"].method
        ),
        opportunities_missing_amount=sum(
            1
            for row in linked_opportunities
            if row.amount_mode == "unknown"
        ),
        opportunities_missing_close=sum(
            1
            for row in linked_opportunities
            if row.expected_close_precision == "unknown"
        ),
        stale_opportunities=sum(
            1
            for row in linked_opportunities
            if row.status == "open"
            and (
                last_visit_by_opp.get(row.id) is None
                or last_visit_by_opp[row.id] < stale_cutoff
            )
        ),
    )

    is_hr = principal.user.role_code == "hr_ops"
    visible_people = [] if is_hr else people
    visible_repeat_groups = (
        []
        if is_hr
        else [VisitRepeatGroup(**item) for item in repeat_groups]
    )
    suppressed_team_count = 0
    if is_hr:
        visible_teams: list[VisitTeamMetric] = []
        for team_metric in teams:
            if team_metric.visits + team_metric.repeat_groups < HR_MIN_EVENTS:
                suppressed_team_count += 1
            else:
                visible_teams.append(team_metric)
        teams = visible_teams
        segments = []

    covered_customers = len({item["visit"].customer_id for item in visits})
    summary = VisitEffectivenessSummary(
        completed_visits=len(visits),
        covered_customers=covered_customers,
        assigned_customers=assigned_total,
        coverage_rate=_rate(covered_customers, assigned_total),
        linked_visits=linked_visits,
        opportunity_coverage_rate=_rate(linked_visits, len(visits)),
        repeat_groups=len(repeat_groups),
        progressed_groups=progressed_groups,
        push_rate=_rate(progressed_groups, len(repeat_groups)),
        no_progress_groups=no_progress_groups,
        effective_visits=effective_visits,
        effective_visit_rate=_rate(effective_visits, len(visits)),
        avg_days_between_visits=avg_days_between,
        won_opportunities=sum(
            1 for row in linked_opportunities if row.status == "won"
        ),
    )

    return VisitEffectiveness(
        days=days,
        start_date=start_date,
        end_date=end_date,
        progress_window_days=progress_window,
        definition_version=DEFINITION_VERSION,
        summary=summary,
        people=visible_people,
        teams=teams,
        segments=segments,
        repeat_groups=visible_repeat_groups,
        action_summary=_action_summary(visible_repeat_groups),
        data_quality=data_quality,
        suppressed_team_count=suppressed_team_count,
    )


async def visit_effectiveness_groups(
    db: AsyncSession,
    principal: Principal,
    days: int,
    *,
    team_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    industry: str | None = None,
    action: str | None = None,
    progress: str | None = None,
    query: str | None = None,
    limit: int = 15,
    offset: int = 0,
) -> VisitRepeatGroupPage:
    """Server-side filtered and paginated repeat-visit groups."""
    result = await visit_effectiveness(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        industry=industry,
    )
    rows = list(result.repeat_groups)
    if action:
        rows = [item for item in rows if item.action == action]
    if progress == "yes":
        rows = [item for item in rows if item.progressed]
    elif progress == "no":
        rows = [item for item in rows if not item.progressed]
    if query:
        text = query.strip().lower()
        rows = [
            item
            for item in rows
            if text
            in (
                f"{item.customer_name} {item.opportunity_name or ''} "
                f"{item.owner_name}"
            ).lower()
        ]
    return VisitRepeatGroupPage(
        items=rows[offset : offset + limit],
        total=len(rows),
        limit=limit,
        offset=offset,
        action_summary=result.action_summary,
    )


async def create_no_progress_tasks(
    db: AsyncSession,
    principal: Principal,
    days: int,
    *,
    team_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    industry: str | None = None,
    action: str | None = None,
) -> VisitFollowupTaskResult:
    if action is not None:
        if action not in ACTION_BY_KEY:
            raise ValueError(f"未知行动类别：{action}")
        if action == "progressed":
            raise ValueError("「已推进」类别不生成跟进任务")

    result = await visit_effectiveness(
        db,
        principal,
        days,
        team_id=team_id,
        owner_id=owner_id,
        industry=industry,
    )
    action_token = action or ACTION_TOKEN_ALL
    created_ids: list[uuid.UUID] = []
    skipped = 0
    now = datetime.now(UTC)
    for group in result.repeat_groups:
        if group.progressed:
            continue
        if action is not None and group.action != action:
            continue
        existing = await db.scalar(
            select(FollowupTask.id).where(
                FollowupTask.idempotency_key.in_(_dedupe_keys(group.last_visit_id))
            )
        )
        if existing is not None:
            skipped += 1
            continue
        label = group.opportunity_name or group.customer_name
        task = FollowupTask(
            opportunity_id=group.opportunity_id,
            visit_id=group.last_visit_id,
            assignee_id=group.owner_user_id or principal.user.id,
            created_by=principal.user.id,
            due_at=now + timedelta(days=3),
            title=f"跟进「{label}」：重复拜访无进展",
            status="open",
            priority="high",
            idempotency_key=_task_key(action_token, group.last_visit_id),
        )
        db.add(task)
        await db.flush()
        created_ids.append(task.id)
    if created_ids:
        await write_audit(
            db,
            actor_user_id=principal.user.id,
            action="visit_effectiveness.tasks_created",
            entity_type="dashboard",
            after_snapshot={
                "days": days,
                "action": action_token,
                "team_id": str(team_id) if team_id else None,
                "owner_id": str(owner_id) if owner_id else None,
                "created": len(created_ids),
                "task_ids": [str(item) for item in created_ids],
            },
        )
        await db.commit()
    return VisitFollowupTaskResult(
        created=len(created_ids),
        skipped=skipped,
        task_ids=created_ids,
    )
