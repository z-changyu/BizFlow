"""Execute one AgentRun through the LangGraph workflow."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import build_graph
from app.agent.runs import mark_run_failed
from app.llm.base import LLMProvider
from app.models import AgentEvent, AgentRun


async def execute_agent_run(
    db: AsyncSession, run_id: uuid.UUID, provider: LLMProvider
) -> AgentRun | None:
    run = await db.get(AgentRun, run_id)
    if run is None:
        return None
    if run.status == "completed":
        return run

    run.status = "running"
    await db.commit()

    start_seq = await db.scalar(
        select(func.max(AgentEvent.event_seq)).where(
            AgentEvent.agent_run_id == run.id
        )
    )
    try:
        graph = build_graph(db, provider, run)
        await graph.ainvoke(
            {"run_id": str(run.id), "event_seq": start_seq or 0}
        )
        await db.refresh(run)
        return run
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        return await mark_run_failed(
            db,
            run_id,
            getattr(exc, "code", "agent_error"),
            str(exc),
        )
