"""Outbox queue helpers."""

from arq import create_pool
from arq.connections import RedisSettings

from app.core.config import settings


async def enqueue_notify_delivery() -> bool:
    """Nudge notify-worker; cron delivery remains the fallback."""
    try:
        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await redis.enqueue_job(
                "deliver_outbox", _queue_name=settings.arq_notify_queue
            )
        finally:
            await redis.aclose()
        return True
    except Exception:  # noqa: BLE001
        return False
