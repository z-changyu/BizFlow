import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Team, Visit
from tests.helpers import auth_headers, create_user, login, seed_role


async def test_contact_create_list_and_update(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    customer_id = customer.json()["id"]

    created = await client.post(
        "/api/contacts",
        json={
            "customer_id": customer_id,
            "name": "张三",
            "email": "zhang@example.com",
            "title": "技术负责人",
        },
        headers=headers,
    )
    assert created.status_code == 201
    contact_id = created.json()["id"]
    assert created.json()["customer_id"] == customer_id

    listed = await client.get(f"/api/contacts?customer_id={customer_id}")
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["张三"]

    updated = await client.patch(
        f"/api/contacts/{contact_id}",
        json={"title": "采购经理"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "采购经理"


async def test_visit_create_list_and_update(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    customer_id = customer.json()["id"]
    contact = await client.post(
        "/api/contacts",
        json={"customer_id": customer_id, "name": "张三"},
        headers=headers,
    )
    contact_id = contact.json()["id"]
    opportunity = await client.post(
        "/api/opportunities",
        json={"customer_id": customer_id, "name": "拜访关联商机"},
        headers=headers,
    )
    opportunity_id = opportunity.json()["id"]

    created = await client.post(
        "/api/visits",
        json={
            "customer_id": customer_id,
            "primary_contact_id": contact_id,
            "opportunity_id": opportunity_id,
            "purpose": "needs_confirmed",
            "method": "onsite",
            "visit_at": "2026-12-05T10:00:00+08:00",
            "raw_notes": "初次拜访",
        },
        headers=headers,
    )
    assert created.status_code == 201
    visit_id = created.json()["id"]
    assert created.json()["status"] == "planned"
    assert created.json()["owner_user_id"] == str(sales.id)
    assert created.json()["opportunity_id"] == opportunity_id
    assert created.json()["purpose"] == "needs_confirmed"
    assert created.json()["method"] == "onsite"

    updated = await client.patch(
        f"/api/visits/{visit_id}",
        json={
            "status": "completed",
            "purpose": "solution_demo",
            "method": "remote",
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"
    assert updated.json()["purpose"] == "solution_demo"
    assert updated.json()["method"] == "remote"

    listed = await client.get(f"/api/visits?customer_id={customer_id}")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [visit_id]


async def test_visit_rejects_contact_from_another_customer(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    customer_a = await client.post(
        "/api/customers", json={"name": "客户 A"}, headers=headers
    )
    customer_b = await client.post(
        "/api/customers", json={"name": "客户 B"}, headers=headers
    )
    contact_b = await client.post(
        "/api/contacts",
        json={"customer_id": customer_b.json()["id"], "name": "B 联系人"},
        headers=headers,
    )

    response = await client.post(
        "/api/visits",
        json={
            "customer_id": customer_a.json()["id"],
            "primary_contact_id": contact_b.json()["id"],
            "visit_at": "2026-12-05T10:00:00+08:00",
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


async def test_visit_requires_timezone(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )

    response = await client.post(
        "/api/visits",
        json={
            "customer_id": customer.json()["id"],
            "visit_at": "2026-12-05T10:00:00",
        },
        headers=headers,
    )

    assert response.status_code == 422


async def test_contact_hidden_across_teams(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )

    sales_headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=sales_headers
    )
    contact = await client.post(
        "/api/contacts",
        json={"customer_id": customer.json()["id"], "name": "张三"},
        headers=sales_headers,
    )

    await login(client, other.email)
    response = await client.get(f"/api/contacts/{contact.json()['id']}")

    assert response.status_code == 404


async def test_visit_delete_is_soft_and_hidden(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    visit = await client.post(
        "/api/visits",
        json={
            "customer_id": customer.json()["id"],
            "visit_at": "2026-12-05T10:00:00+08:00",
            "raw_notes": "待删除拜访",
        },
        headers=headers,
    )
    visit_id = visit.json()["id"]

    deleted = await client.delete(f"/api/visits/{visit_id}", headers=headers)

    assert deleted.status_code == 204
    listed = await client.get(f"/api/visits?customer_id={customer.json()['id']}")
    assert listed.json() == []
    detail = await client.get(f"/api/visits/{visit_id}")
    assert detail.status_code == 404

    row = await db_session.get(Visit, uuid.UUID(visit_id))
    assert row is not None
    assert row.deleted_at is not None
    assert row.deleted_by == sales.id

    audit = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "visit.delete")
        )
    ).scalar_one()
    assert audit.actor_user_id == sales.id

    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session, email="hr@test.dev", role_code="hr_ops", team_id=org["root"].id
    )
    await login(client, hr.email)
    overview = await client.get("/api/dashboard/overview")
    assert overview.json()["visit_count"] == 0


async def test_delete_visit_hides_other_team(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )

    sales_headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "客户"}, headers=sales_headers
    )
    visit = await client.post(
        "/api/visits",
        json={
            "customer_id": customer.json()["id"],
            "visit_at": "2026-12-05T10:00:00+08:00",
        },
        headers=sales_headers,
    )

    other_headers = auth_headers(await login(client, other.email))
    response = await client.delete(
        f"/api/visits/{visit.json()['id']}", headers=other_headers
    )

    assert response.status_code == 404
