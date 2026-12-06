"""Start AgentRuns, read suggestions, review and stream agent events."""

import asyncio
import hashlib
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.runs import (
    create_agent_run,
    enqueue_agent_run,
    get_scoped_agent_run,
    list_agent_runs,
)
from app.api.deps import require_permission
from app.db.session import SessionLocal, get_session
from app.models import AgentEvent, AgentRun
from app.schemas.agent import (
    AgentRunOut,
    FixtureOut,
    FixtureRequest,
    ReplayRequest,
)
from app.schemas.review import ReviewRequest, ReviewResult
from app.security.principal import Principal
from app.security.rbac import PermissionKey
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
    await enqueue_agent_run(run.id)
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
                run = await stream_db.get(AgentRun, run_id)
                if run is None or run.status in ("completed", "failed"):
                    break
                await asyncio.sleep(1)
                if asyncio.get_running_loop().time() - last_emit >= 15:
                    yield ": keep-alive\n\n"
                    last_emit = asyncio.get_running_loop().time()

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
