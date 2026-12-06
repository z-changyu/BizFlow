import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.services.storage import check_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """Liveness: no external dependency, always cheap."""
    return {"status": "ok", "service": "bizflow-api", "mode": settings.app_mode}


@router.get("/health/ready")
async def readiness(session: AsyncSession = Depends(get_session)):
    """Readiness: checks PostgreSQL and Redis, returns 503 if any is down."""
    checks: dict[str, str] = {}
    healthy = True

    try:
        await session.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("postgres not ready: %s", exc)
        checks["postgres"] = "error"
        healthy = False

    redis = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        await redis.ping()
        checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("redis not ready: %s", exc)
        checks["redis"] = "error"
        healthy = False
    finally:
        await redis.aclose()

    try:
        check_storage()
        checks["object_storage"] = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("object storage not ready: %s", exc)
        checks["object_storage"] = "error"
        healthy = False

    payload = {"status": "ok" if healthy else "degraded", "checks": checks}
    return JSONResponse(status_code=200 if healthy else 503, content=payload)
