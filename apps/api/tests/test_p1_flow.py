from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team
from tests.helpers import auth_headers, create_user, login, seed_role


async def test_p1_business_flow(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    await seed_role(db_session, "sales_manager")
    await seed_role(db_session, "hr_ops")

    manager = await create_user(
        db_session,
        email="manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    hr = await create_user(
        db_session, email="hr@test.dev", role_code="hr_ops", team_id=org["root"].id
    )

    sales_headers = auth_headers(await login(client, sales.email))
    customer = await client.post(
        "/api/customers", json={"name": "P1 客户"}, headers=sales_headers
    )
    customer_id = customer.json()["id"]

    contact = await client.post(
        "/api/contacts",
        json={"customer_id": customer_id, "name": "客户联系人"},
        headers=sales_headers,
    )
    contact_id = contact.json()["id"]

    visit = await client.post(
        "/api/visits",
        json={
            "customer_id": customer_id,
            "primary_contact_id": contact_id,
            "visit_at": "2026-12-05T10:00:00+08:00",
            "raw_notes": "需求沟通",
        },
        headers=sales_headers,
    )
    visit_id = visit.json()["id"]

    opportunity = await client.post(
        "/api/opportunities",
        json={"customer_id": customer_id, "name": "P1 商机"},
        headers=sales_headers,
    )
    opportunity_id = opportunity.json()["id"]

    patched = await client.patch(
        f"/api/opportunities/{opportunity_id}",
        json={
            "base_version": 1,
            "stage_code": "needs_confirmed",
            "amount_group": {
                "mode": "single",
                "value": "800000",
                "currency": "CNY",
                "is_estimate": True,
                "input_unit": "ten_thousand",
                "source_text": "约 80 万",
            },
        },
        headers=sales_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["opportunity"]["stage_code"] == "needs_confirmed"

    manager_headers = auth_headers(await login(client, manager.email))
    task = await client.post(
        "/api/tasks",
        json={
            "title": "安排产品演示",
            "assignee_id": str(sales.id),
            "opportunity_id": opportunity_id,
            "visit_id": visit_id,
            "due_at": "2026-12-12T18:00:00+08:00",
        },
        headers=manager_headers,
    )
    assert task.status_code == 201
    task_id = task.json()["id"]

    sales_headers = auth_headers(await login(client, sales.email))
    tasks = await client.get("/api/tasks")
    assert [item["id"] for item in tasks.json()] == [task_id]

    done = await client.patch(
        f"/api/tasks/{task_id}", json={"status": "done"}, headers=sales_headers
    )
    assert done.status_code == 200
    assert done.json()["status"] == "done"

    await login(client, hr.email)
    assert (await client.get("/api/customers")).status_code == 403
    assert (await client.get("/api/tasks")).status_code == 403
