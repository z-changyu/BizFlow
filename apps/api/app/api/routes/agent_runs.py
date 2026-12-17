"""Start AgentRuns, read suggestions, review and stream agent events."""

import asyncio
import hashlib
import json
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runs import (
    create_agent_run,
    enqueue_agent_run,
    get_scoped_agent_run,
    list_agent_runs,
    mark_run_failed,
)
from app.api.deps import require_permission
from app.db.session import SessionLocal, get_session
from app.models import AgentEvent, AgentRun, Visit
from app.schemas.agent import (
    AgentRunOut,
    AgentUsageOut,
    FixtureOut,
    FixtureRequest,
    ReplayRequest,
)
from app.schemas.review import ReviewRequest, ReviewResult
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_visit
from app.services.fixtures import record_agent_run_fixture, replay_fixture
from app.services.outbox import enqueue_notify_delivery
from app.services.review import ReviewService

router = APIRouter(tags=["agent-runs"])
agent_read = require_permission(PermissionKey.VISIT_READ)
agent_write = require_permission(PermissionKey.VISIT_WRITE, csrf=True)
review_write = require_permission(PermissionKey.OPPORTUNITY_WRITE, csrf=True)
fixture_write = require_permission(PermissionKey.AUDIT_READ, csrf=True)


def agent_run_out(run: AgentRun) -> AgentRunOut:
    return AgentRunOut(
        id=run.id,
        visit_id=run.visit_id,
        status=run.status,
        review_status=run.review_status,
        provider=run.provider,
        model=run.model,
        prompt_version=run.prompt_version,
        schema_version=run.schema_version,
        workflow_version=run.workflow_version,
        confidence_policy_version=run.confidence_policy_version,
        diff=run.diff_snapshot,
        output=run.output_snapshot,
        usage=run.llm_usage,
        cost=run.llm_cost,
        cost_currency=run.llm_cost_currency,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def review_request_hash(run_id: uuid.UUID, payload: ReviewRequest) -> str:
    canonical = json.dumps(
        {
            "run_id": str(run_id),
            "payload": payload.model_dump(mode="json", exclude_none=True),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@router.post(
    "/visits/{visit_id}/analyze",
    response_model=AgentRunOut,
    status_code=201,
)
async def analyze_visit(
    visit_id: uuid.UUID,
    principal: Principal = Depends(agent_write),
    db: AsyncSession = Depends(get_session),
) -> AgentRunOut:
    visit = await get_scoped_visit(db, visit_id, principal)
    run = await create_agent_run(db, visit=visit, principal=principal)
    await db.commit()
    await db.refresh(run)
    if not await enqueue_agent_run(run.id):
        # Never leave a run stuck in queued when the worker cannot pick it up.
        await mark_run_failed(
            db, run.id, "enqueue_failed", "任务入队失败，请稍后重试"
        )
        raise HTTPException(
            status_code=503,
            detail="分析任务入队失败，请稍后重试",
        )
    return agent_run_out(run)


@router.get(
    "/visits/{visit_id}/agent-runs",
    response_model=list[AgentRunOut],
)
async def list_visit_agent_runs(
    visit_id: uuid.UUID,
    principal: Principal = Depends(agent_read),
    db: AsyncSession = Depends(get_session),
) -> list[AgentRunOut]:
    runs = await list_agent_runs(db, visit_id=visit_id, principal=principal)
    return [agent_run_out(run) for run in runs]


@router.get("/agent-runs/usage", response_model=AgentUsageOut)
async def agent_usage(
    principal: Principal = Depends(agent_read),
    db: AsyncSession = Depends(get_session),
) -> AgentUsageOut:
    """Aggregate LLM token usage and cost over the runs the caller can see."""
    stmt = (
        select(AgentRun)
        .join(Visit, Visit.id == AgentRun.visit_id)
        .where(Visit.deleted_at.is_(None))
    )
    predicate = build_scope_filter(
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    runs = (await db.execute(stmt)).scalars().all()

    totals = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cached_tokens": 0,
    }
    cost = Decimal("0")
    currency: str | None = None
    cost_seen = False
    for run in runs:
        usage = run.llm_usage or {}
        for key in totals:
            totals[key] += int(usage.get(key, 0) or 0)
        if run.llm_cost is not None:
            cost += run.llm_cost
            cost_seen = True
            currency = currency or run.llm_cost_currency
    return AgentUsageOut(
        run_count=len(runs),
        prompt_tokens=totals["prompt_tokens"],
        completion_tokens=totals["completion_tokens"],
        total_tokens=totals["total_tokens"],
        cached_tokens=totals["cached_tokens"],
        cost=cost if cost_seen else None,
        cost_currency=currency if cost_seen else None,
    )


@router.get("/agent-runs/{run_id}", response_model=AgentRunOut)
async def get_agent_run(
    run_id: uuid.UUID,
    principal: Principal = Depends(agent_read),
    db: AsyncSession = Depends(get_session),
) -> AgentRunOut:
    run = await get_scoped_agent_run(db, run_id, principal)
    return agent_run_out(run)


@router.post("/agent-runs/{run_id}/fixture", response_model=FixtureOut)
async def record_fixture(
    run_id: uuid.UUID,
    payload: FixtureRequest | None = None,
    principal: Principal = Depends(fixture_write),
    db: AsyncSession = Depends(get_session),
) -> FixtureOut:
    result = await record_agent_run_fixture(
        db, run_id, payload.fixture_id if payload else None
    )
    return FixtureOut(**result)


@router.post("/visits/{visit_id}/replay", response_model=AgentRunOut)
async def replay_visit(
    visit_id: uuid.UUID,
    payload: ReplayRequest,
    principal: Principal = Depends(fixture_write),
    db: AsyncSession = Depends(get_session),
) -> AgentRunOut:
    run = await replay_fixture(
        db,
        visit_id=visit_id,
        fixture_id=payload.fixture_id,
        principal=principal,
    )
    return agent_run_out(run)


@router.post("/agent-runs/{run_id}/review", response_model=ReviewResult)
async def review_agent_run(
    run_id: uuid.UUID,
    payload: ReviewRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(review_write),
    db: AsyncSession = Depends(get_session),
) -> ReviewResult:
    if idempotency_key is None or not idempotency_key.strip():
        raise HTTPException(status_code=400, detail="缺少 Idempotency-Key")
    key = idempotency_key.strip()
    if len(key) > 128:
        raise HTTPException(status_code=400, detail="Idempotency-Key 过长")

    try:
        result = await ReviewService(db).review(
            run_id=run_id,
            principal=principal,
            idempotency_key=key,
            request_hash=review_request_hash(run_id, payload),
            payload=payload,
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    if not result.replayed:
        await enqueue_notify_delivery()
    return result


@router.post("/agent-runs/{run_id}/reopen", response_model=AgentRunOut)
async def reopen_agent_run(
    run_id: uuid.UUID,
    principal: Principal = Depends(review_write),
    db: AsyncSession = Depends(get_session),
) -> AgentRunOut:
    """Return a rejected or deferred run to pending review.

    Only runs that never wrote business data can be reopened; an approved run
    has already updated the opportunity and must go through a new analysis.
    """
    run = await get_scoped_agent_run(db, run_id, principal)
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="AgentRun 尚未完成，不能撤销审阅")
    if run.review_status not in ("rejected", "deferred"):
        raise HTTPException(
            status_code=409,
            detail="只有已拒绝或已暂缓的 AgentRun 可以撤销审阅",
        )
    run.review_status = "pending"
    await db.commit()
    await db.refresh(run)
    return agent_run_out(run)


@router.get("/agent-runs/{run_id}/events")
async def stream_agent_events(
    run_id: uuid.UUID,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    principal: Principal = Depends(agent_read),
    db: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await get_scoped_agent_run(db, run_id, principal)
    start_seq = (
        int(last_event_id)
        if last_event_id and last_event_id.isdigit()
        else 0
    )

    async def generator():
        last_seq = start_seq
        last_emit = asyncio.get_running_loop().time()
        # Poll with a bounded backoff: 1s while events flow, growing to 3s when
        # the run is idle, so concurrent runs do not hammer the database.
        interval = 1.0
        async with SessionLocal() as stream_db:
            while True:
                events = (
                    await stream_db.execute(
                        select(AgentEvent)
                        .where(
                            AgentEvent.agent_run_id == run_id,
                            AgentEvent.event_seq > last_seq,
                        )
                        .order_by(AgentEvent.event_seq)
                    )
                ).scalars().all()
                for event in events:
                    last_seq = event.event_seq
                    payload = json.dumps(
                        event.payload or {}, ensure_ascii=False
                    )
                    yield (
                        f"id: {event.event_seq}\n"
                        f"event: {event.event_type}\n"
                        f"data: {payload}\n\n"
                    )
                    last_emit = asyncio.get_running_loop().time()
                    interval = 1.0
                run = await stream_db.get(AgentRun, run_id)
                if run is None or run.status in ("completed", "failed"):
                    break
                await asyncio.sleep(interval)
                interval = min(3.0, interval * 1.5)
                if asyncio.get_running_loop().time() - last_emit >= 15:
                    yield ": keep-alive\n\n"
                    last_emit = asyncio.get_running_loop().time()

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
