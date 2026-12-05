"""Deliver outbox events and turn them into in-app notifications."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.models import IdempotencyRecord, Notification, OutboxEvent

MAX_ATTEMPTS = 5
BACKOFF_BASE_SECONDS = 2
BACKOFF_CAP_SECONDS = 300


async def _handle_event(db: AsyncSession, event: OutboxEvent) -> None:
    if event.event_type != "agent_run.reviewed":
        return
    payload = event.payload or {}
    recipient = payload.get("recipient_user_id")
    if not recipient:
        return
    existing = await db.scalar(
        select(Notification.id).where(Notification.dedupe_key == event.dedupe_key)
    )
    if existing is not None:
        return
    db.add(
        Notification(
            user_id=uuid.UUID(str(recipient)),
            type="agent_run.reviewed",
            title=str(payload.get("title") or "AI 建议已处理")[:200],
            body=payload.get("body"),
            link=payload.get("link"),
            dedupe_key=event.dedupe_key,
        )
    )
    await db.flush()


async def deliver_outbox(ctx, limit: int = 20) -> dict[str, int]:
    delivered = 0
    failed = 0
    dead = 0
    async with SessionLocal() as db:
        for _ in range(limit):
            event = (
                await db.execute(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.status == "pending",
                        OutboxEvent.next_attempt_at <= func.now(),
                    )
                    .order_by(OutboxEvent.created_at, OutboxEvent.id)
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
            ).scalars().first()
            if event is None:
                break

            event_id = event.id
            attempts = event.attempts + 1
            event.attempts = attempts
            try:
                await _handle_event(db, event)
                event.status = "delivered"
                event.delivered_at = datetime.now(UTC)
                event.last_error = None
                delivered += 1
            except Exception as exc:  # noqa: BLE001
                await db.rollback()
                event = await db.get(OutboxEvent, event_id)
                if event is None:
                    continue
                event.attempts = attempts
                event.last_error = str(exc)[:2000]
                if attempts >= MAX_ATTEMPTS:
                    event.status = "dead"
                    dead += 1
                else:
                    event.status = "pending"
                    event.next_attempt_at = datetime.now(UTC) + timedelta(
                        seconds=min(
                            BACKOFF_CAP_SECONDS,
                            BACKOFF_BASE_SECONDS**attempts,
                        )
                    )
                    failed += 1
            await db.commit()
    return {"delivered": delivered, "failed": failed, "dead": dead}


async def cleanup_idempotency(ctx) -> dict[str, int]:
    async with SessionLocal() as db:
        result = await db.execute(
            delete(IdempotencyRecord).where(
                IdempotencyRecord.expires_at.is_not(None),
                IdempotencyRecord.expires_at < func.now(),
            )
        )
        await db.commit()
        return {"deleted": result.rowcount or 0}

