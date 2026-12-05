"""Outbox delivery worker tests."""

from datetime import UTC, datetime, timedelta

import worker.notify as notify_worker
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification, OutboxEvent, Team
from tests.test_agent_workflow import _seed_agent_env


class _SessionScope:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


def _event(env: dict, dedupe_key: str = "outbox-1") -> OutboxEvent:
    return OutboxEvent(
        event_type="agent_run.reviewed",
        aggregate_type="agent_run",
        aggregate_id=None,
        payload={
            "recipient_user_id": str(env["user"].id),
            "title": "AI 建议已确认",
            "body": "商机「星海科技-数据平台」已更新",
            "link": "/agent-runs/demo",
        },
        dedupe_key=dedupe_key,
        status="pending",
        attempts=0,
        next_attempt_at=datetime.now(UTC) - timedelta(seconds=1),
    )


async def test_outbox_delivers_once(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    env = await _seed_agent_env(db_session, org)
    event = _event(env)
    db_session.add(event)
    await db_session.commit()
    monkeypatch.setattr(
        notify_worker, "SessionLocal", lambda: _SessionScope(db_session)
    )

    first = await notify_worker.deliver_outbox(None)
    assert first == {"delivered": 1, "failed": 0, "dead": 0}
    await db_session.refresh(event)
    assert event.status == "delivered"
    assert event.delivered_at is not None
    assert event.attempts == 1

    notifications = (
        await db_session.execute(
            select(Notification).where(
                Notification.dedupe_key == "outbox-1"
            )
        )
    ).scalars().all()
    assert len(notifications) == 1
    assert notifications[0].user_id == env["user"].id
    assert notifications[0].title == "AI 建议已确认"

    second = await notify_worker.deliver_outbox(None)
    assert second == {"delivered": 0, "failed": 0, "dead": 0}
    count = await db_session.scalar(
        select(func.count()).select_from(Notification)
    )
    assert count == 1


async def test_outbox_retries_then_dead_letters(
    db_session: AsyncSession, org: dict[str, Team], monkeypatch
) -> None:
    env = await _seed_agent_env(db_session, org)
    event = _event(env, dedupe_key="outbox-fail")
    db_session.add(event)
    await db_session.commit()
    monkeypatch.setattr(
        notify_worker, "SessionLocal", lambda: _SessionScope(db_session)
    )

    async def boom(db, row) -> None:
        raise RuntimeError("通知服务不可用")

    monkeypatch.setattr(notify_worker, "_handle_event", boom)

    for _ in range(notify_worker.MAX_ATTEMPTS):
        event.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        await db_session.commit()
        result = await notify_worker.deliver_outbox(None)
        assert result["delivered"] == 0
        await db_session.refresh(event)

    assert event.status == "dead"
    assert event.attempts == notify_worker.MAX_ATTEMPTS
    assert "通知服务不可用" in (event.last_error or "")
    count = await db_session.scalar(
        select(func.count()).select_from(Notification)
    )
    assert count == 0
