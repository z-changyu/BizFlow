"""Execute one AgentRun through the LangGraph workflow."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import build_graph
from app.agent.runs import mark_run_failed
from app.llm.base import LLMProvider, LLMUsage
from app.llm.pricing import aggregate_usage, estimate_cost
from app.models import AgentEvent, AgentRun


async def _record_llm_trace(
    db: AsyncSession,
    run: AgentRun,
    usages: list[LLMUsage],
    calls: list[dict],
) -> None:
    usage = aggregate_usage(usages)
    if usage is not None:
        cost, currency = estimate_cost(usage)
        run.llm_usage = usage
        run.llm_cost = cost
        run.llm_cost_currency = currency if cost is not None else None
    if calls:
        run.llm_calls = calls
    if usage is not None or calls:
        await db.commit()
        await db.refresh(run)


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

    usage_start = len(getattr(provider, "usage", []))
    call_start = len(getattr(provider, "call_log", []))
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
        await _record_llm_trace(
            db,
            run,
            getattr(provider, "usage", [])[usage_start:],
            getattr(provider, "call_log", [])[call_start:],
        )
        return run
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        # Drop the events this attempt emitted so a retry starts from a clean
        # sequence; the failure itself is recorded on the run.
        await db.execute(
            delete(AgentEvent).where(
                AgentEvent.agent_run_id == run_id,
                AgentEvent.event_seq > (start_seq or 0),
            )
        )
        failed = await mark_run_failed(
            db,
            run_id,
            getattr(exc, "code", "agent_error"),
            str(exc),
        )
        if failed is not None:
            await _record_llm_trace(
                db,
                failed,
                getattr(provider, "usage", [])[usage_start:],
                getattr(provider, "call_log", [])[call_start:],
            )
        return failed
