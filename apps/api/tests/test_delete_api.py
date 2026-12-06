"""Soft-delete and task-cancel API tests."""

import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Contact, FollowupTask, Team
from tests.helpers import (
    auth_headers,
    create_customer,
    create_opportunity,
    create_user,
    login,
    seed_role,
)


async def _headers(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
):
    await seed_role(db_session, "sales")
    user = await create_user(
        db_session,
        email="delete@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    customer = await create_customer(db_session, "待删客户", user, org["east"])
    contact = Contact(customer_id=customer.id, name="待删联系人")
    db_session.add(contact)
    opportunity = await create_opportunity(
        db_session, customer, user, org["east"], name="待删商机"
    )
    task = FollowupTask(
        opportunity_id=opportunity.id,
        assignee_id=user.id,
        created_by=user.id,
        title="待删任务",
        status="open",
        priority="normal",
        idempotency_key=f"delete-{uuid.uuid4()}",
    )
    db_session.add(task)
    await db_session.flush()
    return user, customer, contact, opportunity, task, auth_headers(
        await login(client, user.email)
    )


async def test_customer_delete_cascades_soft_delete(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _, customer, contact, opportunity, task, headers = await _headers(
        client, db_session, org
    )

    response = await client.delete(
        f"/api/customers/{customer.id}", headers=headers
    )
    assert response.status_code == 204
    assert (
        await client.get(f"/api/customers/{customer.id}", headers=headers)
    ).status_code == 404
    assert (
        await client.get(
            f"/api/contacts?customer_id={customer.id}", headers=headers
        )
    ).json() == []
    assert (
        await client.get(
            f"/api/opportunities?customer_id={customer.id}", headers=headers
        )
    ).json() == []
    await db_session.refresh(task)
    assert task.status == "cancelled"

    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "customer.delete")
    )
    assert audit is not None
    assert audit.before_snapshot["opportunities"] == 1


async def test_contact_delete_is_hidden_and_audited(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _, customer, contact, _, _, headers = await _headers(
        client, db_session, org
    )

    response = await client.delete(
        f"/api/contacts/{contact.id}", headers=headers
    )
    assert response.status_code == 204
    assert (
        await client.get(f"/api/contacts/{contact.id}", headers=headers)
    ).status_code == 404
    listed = await client.get(
        f"/api/contacts?customer_id={customer.id}", headers=headers
    )
    assert listed.json() == []
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "contact.delete")
    )
    assert audit is not None


async def test_opportunity_delete_is_hidden_and_audited(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _, customer, _, opportunity, task, headers = await _headers(
        client, db_session, org
    )

    response = await client.delete(
        f"/api/opportunities/{opportunity.id}", headers=headers
    )
    assert response.status_code == 204
    assert (
        await client.get(
            f"/api/opportunities/{opportunity.id}", headers=headers
        )
    ).status_code == 404
    await db_session.refresh(task)
    assert task.status == "cancelled"
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "opportunity.delete")
    )
    assert audit is not None


async def test_task_delete_cancels_and_audits(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    _, _, _, _, task, headers = await _headers(client, db_session, org)

    response = await client.delete(
        f"/api/tasks/{task.id}", headers=headers
    )
    assert response.status_code == 204
    fetched = await client.get(f"/api/tasks/{task.id}", headers=headers)
    assert fetched.json()["status"] == "cancelled"
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "task.cancel")
    )
    assert audit is not None
    assert audit.before_snapshot["status"] == "open"
