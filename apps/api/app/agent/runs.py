"""AgentRun creation, scoped loading, queueing and failure marking."""

import uuid
from datetime import UTC, datetime

from arq import create_pool
from arq.connections import RedisSettings
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.versions import PROMPT_VERSION, SCHEMA_VERSION, WORKFLOW_VERSION
from app.core.config import settings
from app.domain.errors import EntityNotFoundError
from app.models import AgentEvent, AgentRun, Visit
from app.security.principal import Principal
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_visit


def _scope_snapshot(principal: Principal) -> dict:
    return {
        "user_id": str(principal.user.id),
        "role_code": principal.user.role_code,
        "team_id": str(principal.user.team_id) if principal.user.team_id else None,
        "scope_type": principal.scope_type,
        "captured_at": datetime.now(UTC).isoformat(),
    }


async def create_agent_run(
    db: AsyncSession, *, visit: Visit, principal: Principal
) -> AgentRun:
    run = AgentRun(
        visit_id=visit.id,
        created_by_user_id=principal.user.id,
        scope_snapshot=_scope_snapshot(principal),
        scope_policy_version="v1",
        status="queued",
        review_status="pending",
        provider="fixture" if settings.is_fixture_mode else settings.llm_provider,
        model="fixture" if settings.is_fixture_mode else (settings.llm_model or None),
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        workflow_version=WORKFLOW_VERSION,
        confidence_policy_version=settings.confidence_policy_version,
    )
    db.add(run)
    await db.flush()
    return run


async def get_scoped_agent_run(
    db: AsyncSession, run_id: uuid.UUID, principal: Principal
) -> AgentRun:
    stmt = (
        select(AgentRun)
        .join(Visit, Visit.id == AgentRun.visit_id)
        .where(AgentRun.id == run_id, Visit.deleted_at.is_(None))
    )
    predicate = build_scope_filter(
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    run = (await db.execute(stmt)).scalar_one_or_none()
    if run is None:
        raise EntityNotFoundError("AgentRun 不存在或不在当前数据范围内")
    return run


async def list_agent_runs(
    db: AsyncSession, *, visit_id: uuid.UUID, principal: Principal
) -> list[AgentRun]:
    visit = await get_scoped_visit(db, visit_id, principal)
    stmt = (
        select(AgentRun)
        .where(AgentRun.visit_id == visit.id)
        .order_by(AgentRun.created_at.desc())
        .limit(20)
    )
    return list((await db.execute(stmt)).scalars().all())


async def enqueue_agent_run(run_id: uuid.UUID) -> bool:
    try:
        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await redis.enqueue_job(
                "run_agent", str(run_id), _queue_name=settings.arq_agent_queue
            )
        finally:
            await redis.aclose()
        return True
    except Exception:  # noqa: BLE001
        return False


async def mark_run_failed(
    db: AsyncSession, run_id: uuid.UUID, code: str, message: str
) -> AgentRun | None:
    run = await db.get(AgentRun, run_id)
    if run is None:
        return None
    run.status = "failed"
    run.output_snapshot = {"error": {"code": code, "message": message[:2000]}}
    await db.commit()
    seq = await db.scalar(
        select(func.max(AgentEvent.event_seq)).where(
            AgentEvent.agent_run_id == run.id
        )
    )
    db.add(
        AgentEvent(
            agent_run_id=run.id,
            event_seq=(seq or 0) + 1,
            event_type="agent.run.failed",
            payload={"code": code, "message": message[:500]},
        )
    )
    await db.commit()
    await db.refresh(run)
    return run
