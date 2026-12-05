"""Idempotency TTL cleanup test."""

from datetime import UTC, datetime, timedelta

import worker.notify as notify_worker
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IdempotencyRecord


class _SessionScope:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


async def test_cleanup_idempotency_removes_only_expired(
    db_session: AsyncSession, monkeypatch
) -> None:
    now = datetime.now(UTC)
    expired = IdempotencyRecord(
        scope="agent_review:test",
        idempotency_key="expired",
        request_hash="hash-expired",
        status="completed",
        expires_at=now - timedelta(seconds=1),
    )
    alive = IdempotencyRecord(
        scope="agent_review:test",
        idempotency_key="alive",
        request_hash="hash-alive",
        status="completed",
        expires_at=now + timedelta(days=1),
    )
    never = IdempotencyRecord(
        scope="agent_review:test",
        idempotency_key="never",
        request_hash="hash-never",
        status="completed",
        expires_at=None,
    )
    db_session.add_all([expired, alive, never])
    await db_session.commit()
    monkeypatch.setattr(
        notify_worker, "SessionLocal", lambda: _SessionScope(db_session)
    )

    result = await notify_worker.cleanup_idempotency(None)

    assert result == {"deleted": 1}
    remaining = await db_session.scalar(
        select(func.count()).select_from(IdempotencyRecord)
    )
    assert remaining == 2
