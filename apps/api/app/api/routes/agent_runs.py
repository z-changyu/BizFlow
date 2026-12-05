"""Start AgentRuns, read suggestions and stream agent events."""

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends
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
from app.schemas.agent import AgentRunOut
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.services.access import get_scoped_visit

router = APIRouter(tags=["agent-runs"])
agent_read = require_permission(PermissionKey.VISIT_READ)
agent_write = require_permission(PermissionKey.VISIT_WRITE, csrf=True)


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
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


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


@router.get("/agent-runs/{run_id}/events")
async def stream_agent_events(
    run_id: uuid.UUID,
    principal: Principal = Depends(agent_read),
    db: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    await get_scoped_agent_run(db, run_id, principal)

    async def generator():
        last_seq = 0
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
                run = await stream_db.get(AgentRun, run_id)
                if run is None or run.status in ("completed", "failed"):
                    break
                await asyncio.sleep(1)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
