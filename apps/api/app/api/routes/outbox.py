"""Admin visibility and retry for Outbox dead letters."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.domain.errors import EntityNotFoundError, OutboxStateError
from app.models import OutboxEvent
from app.schemas.outbox import OutboxEventOut
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.services.outbox import enqueue_notify_delivery

router = APIRouter(prefix="/outbox", tags=["outbox"])
outbox_read = require_permission(PermissionKey.AUDIT_READ)
outbox_write = require_permission(PermissionKey.AUDIT_READ, csrf=True)


@router.get("", response_model=list[OutboxEventOut])
async def list_outbox_events(
    status: Literal["pending", "delivering", "delivered", "dead"] | None = Query(
        None
    ),
    limit: int = Query(50, ge=1, le=200),
    principal: Principal = Depends(outbox_read),
    db: AsyncSession = Depends(get_session),
) -> list[OutboxEvent]:
    stmt = (
        select(OutboxEvent)
        .order_by(OutboxEvent.created_at.desc(), OutboxEvent.id)
        .limit(limit)
    )
    if status is not None:
        stmt = stmt.where(OutboxEvent.status == status)
    return list((await db.execute(stmt)).scalars().all())


@router.post("/{event_id}/retry", response_model=OutboxEventOut)
async def retry_outbox_event(
    event_id: uuid.UUID,
    principal: Principal = Depends(outbox_write),
    db: AsyncSession = Depends(get_session),
) -> OutboxEvent:
    event = await db.get(OutboxEvent, event_id)
    if event is None:
        raise EntityNotFoundError("Outbox 事件不存在")
    if event.status != "dead":
        raise OutboxStateError("只有 dead-letter 事件可以重试")
    event.status = "pending"
    event.attempts = 0
    event.next_attempt_at = datetime.now(UTC)
    event.last_error = None
    event.delivered_at = None
    await db.commit()
    await db.refresh(event)
    await enqueue_notify_delivery()
    return event
