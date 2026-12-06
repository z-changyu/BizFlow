"""Deliver outbox events and turn them into in-app notifications."""

import asyncio
import logging
import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import IdempotencyRecord, Notification, OutboxEvent, User

MAX_ATTEMPTS = 5
BACKOFF_BASE_SECONDS = 2
BACKOFF_CAP_SECONDS = 300
logger = logging.getLogger(__name__)


def _send_email(recipient: str, title: str, body: str) -> None:
    if not settings.smtp_host or not settings.smtp_from:
        return
    message = EmailMessage()
    message["Subject"] = title
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message.set_content(body)
    if settings.smtp_use_tls:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)


async def _send_external(delivery: dict | None) -> None:
    if not delivery:
        return
    title = delivery["title"]
    body = delivery["body"]
    link = delivery.get("link")
    try:
        if settings.notify_webhook_url:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    settings.notify_webhook_url,
                    json={
                        "title": title,
                        "body": body,
                        "link": link,
                        "user_id": delivery.get("user_id"),
                    },
                )
                response.raise_for_status()
        recipient = delivery.get("email")
        if recipient:
            await asyncio.to_thread(_send_email, recipient, title, body)
    except Exception:  # noqa: BLE001
        logger.exception("external notification delivery failed")


async def _handle_event(db: AsyncSession, event: OutboxEvent) -> dict | None:
    if event.event_type != "agent_run.reviewed":
        return None
    payload = event.payload or {}
    recipient = payload.get("recipient_user_id")
    if not recipient:
        return None
    existing = await db.scalar(
        select(Notification.id).where(Notification.dedupe_key == event.dedupe_key)
    )
    if existing is not None:
        return None
    user = await db.get(User, uuid.UUID(str(recipient)))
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
    return {
        "title": str(payload.get("title") or "AI 建议已处理"),
        "body": str(payload.get("body") or ""),
        "link": payload.get("link"),
        "user_id": str(recipient),
        "email": user.email if user is not None else None,
    }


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
            delivery = None
            was_delivered = False
            try:
                delivery = await _handle_event(db, event)
                event.status = "delivered"
                event.delivered_at = datetime.now(UTC)
                event.last_error = None
                delivered += 1
                was_delivered = True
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
            if was_delivered:
                await _send_external(delivery)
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

