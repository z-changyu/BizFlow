from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team
from tests.helpers import auth_headers, create_team, create_user, login, seed_role


async def test_sales_creates_and_completes_own_task(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    created = await client.post(
        "/api/tasks",
        json={
            "title": "回访客户",
            "due_at": "2026-12-12T18:00:00+08:00",
        },
        headers=headers,
    )
    assert created.status_code == 201
    task = created.json()
    assert task["assignee_id"] == str(sales.id)
    assert task["status"] == "open"
    assert task["priority"] == "normal"
    task_id = task["id"]

    updated = await client.patch(
        f"/api/tasks/{task_id}", json={"status": "done"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "done"

    listed = await client.get("/api/tasks")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [task_id]


async def test_overdue_filter(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))

    created = await client.post(
        "/api/tasks",
        json={"title": "逾期任务", "due_at": "2020-01-01T00:00:00+08:00"},
        headers=headers,
    )
    task_id = created.json()["id"]

    overdue = await client.get("/api/tasks?overdue=true")
    assert overdue.status_code == 200
    assert [item["id"] for item in overdue.json()] == [task_id]

    await client.patch(
        f"/api/tasks/{task_id}", json={"status": "done"}, headers=headers
    )
    overdue_after = await client.get("/api/tasks?overdue=true")
    assert overdue_after.json() == []


async def test_sales_cannot_assign_task_to_others(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )
    headers = auth_headers(await login(client, sales.email))

    response = await client.post(
        "/api/tasks",
        json={"title": "给别人", "assignee_id": str(other.id)},
        headers=headers,
    )

    assert response.status_code == 403


async def test_manager_assigns_task_to_team_member(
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
    headers = auth_headers(await login(client, manager.email))

    created = await client.post(
        "/api/tasks",
        json={
            "title": "安排产品演示",
            "assignee_id": str(sales.id),
            "due_at": "2026-12-12T18:00:00+08:00",
        },
        headers=headers,
    )

    assert created.status_code == 201
    assert created.json()["assignee_id"] == str(sales.id)

    listed = await client.get("/api/tasks")
    assert [item["id"] for item in listed.json()] == [created.json()["id"]]


async def test_manager_cannot_assign_outside_team(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales_manager")
    manager = await create_user(
        db_session,
        email="manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    outsider_team = await create_team(db_session, "华南组")
    outsider = await create_user(
        db_session,
        email="outsider@test.dev",
        role_code="sales",
        team_id=outsider_team.id,
    )
    headers = auth_headers(await login(client, manager.email))

    response = await client.post(
        "/api/tasks",
        json={"title": "越权分配", "assignee_id": str(outsider.id)},
        headers=headers,
    )

    assert response.status_code == 404


async def test_hr_cannot_read_tasks(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session, email="hr@test.dev", role_code="hr_ops", team_id=org["root"].id
    )
    await login(client, hr.email)

    response = await client.get("/api/tasks")

    assert response.status_code == 403
