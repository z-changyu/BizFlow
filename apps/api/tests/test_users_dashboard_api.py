from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FollowupTask, Team, Visit
from tests.helpers import (
    auth_headers,
    create_customer,
    create_opportunity,
    create_team,
    create_user,
    login,
    seed_role,
)


async def test_manager_lists_team_users(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    await seed_role(db_session, "sales_manager")
    manager = await create_user(
        db_session,
        email="manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    outsider_team = await create_team(db_session, "华南组")
    outsider = await create_user(
        db_session,
        email="outsider@test.dev",
        role_code="sales",
        team_id=outsider_team.id,
    )

    headers = auth_headers(await login(client, manager.email))
    response = await client.get("/api/users", headers=headers)

    assert response.status_code == 200
    ids = {item["id"] for item in response.json()}
    assert str(manager.id) in ids
    assert str(sales.id) in ids
    assert str(outsider.id) not in ids


async def test_sales_cannot_list_users(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    response = await client.get("/api/users", headers=headers)

    assert response.status_code == 403


async def test_hr_dashboard_counts_are_aggregate(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    await seed_role(db_session, "hr_ops")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    customer = await create_customer(db_session, "客户", sales, org["east"])
    await create_opportunity(db_session, customer, sales, org["east"])
    db_session.add(
        Visit(
            customer_id=customer.id,
            owner_user_id=sales.id,
            team_id=org["east"].id,
            visit_at=datetime.now(UTC),
            status="completed",
        )
    )
    db_session.add(
        FollowupTask(
            title="任务",
            assignee_id=sales.id,
            created_by=sales.id,
            due_at=datetime.now(UTC) + timedelta(days=1),
            status="open",
            priority="normal",
        )
    )
    await db_session.flush()

    hr = await create_user(
        db_session, email="hr@test.dev", role_code="hr_ops", team_id=org["root"].id
    )
    await login(client, hr.email)
    response = await client.get("/api/dashboard/overview")

    assert response.status_code == 200
    assert response.json() == {
        "customer_count": 1,
        "visit_count": 1,
        "opportunity_count": 1,
        "open_task_count": 1,
        "overdue_task_count": 0,
    }


async def test_sales_cannot_read_dashboard(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    await login(client, sales.email)

    response = await client.get("/api/dashboard/overview")

    assert response.status_code == 403
