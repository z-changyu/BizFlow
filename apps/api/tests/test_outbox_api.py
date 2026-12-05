"""Outbox admin API tests."""

from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxEvent, Team
from tests.helpers import auth_headers, create_user, login, seed_role


def _event(dedupe_key: str, status: str = "dead") -> OutboxEvent:
    return OutboxEvent(
        event_type="agent_run.reviewed",
        aggregate_type="agent_run",
        aggregate_id=None,
        payload={"recipient_user_id": None},
        dedupe_key=dedupe_key,
        status=status,
        attempts=5 if status == "dead" else 1,
        next_attempt_at=datetime.now(UTC),
        last_error="通知服务不可用" if status == "dead" else None,
    )


async def test_admin_can_list_and_retry_dead_letter(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
    monkeypatch,
) -> None:
    await seed_role(db_session, "admin")
    admin = await create_user(
        db_session,
        email="outbox-admin@test.dev",
        role_code="admin",
        team_id=org["root"].id,
    )
    dead = _event("outbox-api-dead")
    pending = _event("outbox-api-pending", status="pending")
    db_session.add_all([dead, pending])
    await db_session.commit()

    async def noop() -> bool:
        return True

    monkeypatch.setattr(
        "app.api.routes.outbox.enqueue_notify_delivery", noop
    )
    headers = auth_headers(await login(client, admin.email))

    listed = await client.get("/api/outbox?status=dead", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [str(dead.id)]

    retried = await client.post(
        f"/api/outbox/{dead.id}/retry", headers=headers
    )
    assert retried.status_code == 200
    assert retried.json()["status"] == "pending"
    assert retried.json()["attempts"] == 0
    assert retried.json()["last_error"] is None

    conflict = await client.post(
        f"/api/outbox/{dead.id}/retry", headers=headers
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "outbox_state_conflict"

    not_dead = await client.post(
        f"/api/outbox/{pending.id}/retry", headers=headers
    )
    assert not_dead.status_code == 409


async def test_outbox_admin_is_hidden_from_sales(
    client: AsyncClient,
    db_session: AsyncSession,
    org: dict[str, Team],
) -> None:
    from tests.test_agent_workflow import _seed_agent_env

    env = await _seed_agent_env(db_session, org)
    headers = auth_headers(await login(client, env["user"].email))

    assert (await client.get("/api/outbox", headers=headers)).status_code == 403
