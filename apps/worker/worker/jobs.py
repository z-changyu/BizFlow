"""ARQ job functions.

Three queues share one job contract on purpose: a job takes a JSON payload and
returns a JSON result. Real parse / agent / notify implementations land in P2-P4.
"""
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


async def _handle(queue: str, ctx: dict, payload: dict[str, Any] | None) -> dict[str, Any]:
    job_id = ctx.get("job_id")
    started = time.perf_counter()
    logger.info("job.start queue=%s job_id=%s", queue, job_id)
    result = {
        "queue": queue,
        "job_id": job_id,
        "echo": payload or {},
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }
    logger.info("job.done queue=%s job_id=%s", queue, job_id)
    return result


async def parse_ping(ctx: dict, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Placeholder for attachment parsing / OCR jobs (P2)."""
    return await _handle("parse", ctx, payload)


async def agent_ping(ctx: dict, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Placeholder for LangGraph extraction jobs (P3)."""
    return await _handle("agent", ctx, payload)


async def notify_ping(ctx: dict, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Placeholder for outbox delivery / reminders (P4)."""
    return await _handle("notify", ctx, payload)
