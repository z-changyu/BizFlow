"""ARQ job: run one AgentRun through the LangGraph workflow."""

import uuid

from app.agent.runner import execute_agent_run
from app.agent.runs import mark_run_failed
from app.db.session import SessionLocal
from app.llm.factory import build_provider


async def run_agent(ctx, run_id: str) -> dict:
    async with SessionLocal() as db:
        try:
            provider = build_provider()
        except Exception as exc:  # noqa: BLE001
            await mark_run_failed(
                db,
                uuid.UUID(run_id),
                getattr(exc, "code", "llm_config_error"),
                str(exc),
            )
            return {"run_id": run_id, "status": "failed"}
        run = await execute_agent_run(db, uuid.UUID(run_id), provider)
        return {"run_id": run_id, "status": run.status if run else "missing"}
