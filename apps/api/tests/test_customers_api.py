from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team
from tests.helpers import auth_headers, create_user, login, seed_role


async def test_customer_crud_round_trip(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    login_response = await login(client, sales.email)
    headers = auth_headers(login_response)

    created = await client.post(
        "/api/customers",
        json={"name": "新客户", "industry": "制造"},
        headers=headers,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "新客户"
    assert body["owner_user_id"] == str(sales.id)
    assert body["team_id"] == str(org["east"].id)
    assert body["version"] == 1

    customer_id = body["id"]
    detail = await client.get(f"/api/customers/{customer_id}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "新客户"

    updated = await client.patch(
        f"/api/customers/{customer_id}",
        json={"base_version": 1, "name": "改名客户", "status": "inactive"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "改名客户"
    assert updated.json()["status"] == "inactive"
    assert updated.json()["version"] == 2

    listed = await client.get("/api/customers?q=改名")
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["改名客户"]


async def test_customer_update_rejects_stale_version(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    headers = auth_headers(await login(client, sales.email))
    created = await client.post(
        "/api/customers", json={"name": "客户"}, headers=headers
    )
    customer_id = created.json()["id"]

    conflict = await client.patch(
        f"/api/customers/{customer_id}",
        json={"base_version": 99, "name": "冲突"},
        headers=headers,
    )

    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "conflict"


async def test_customer_detail_hides_other_team(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )

    other_headers = auth_headers(await login(client, other.email))
    created = await client.post(
        "/api/customers", json={"name": "别人客户"}, headers=other_headers
    )
    other_customer_id = created.json()["id"]

    await login(client, sales.email)
    response = await client.get(f"/api/customers/{other_customer_id}")
    assert response.status_code == 404

    listed = await client.get("/api/customers")
    assert "别人客户" not in [item["name"] for item in listed.json()]


async def test_customer_create_requires_csrf(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    await login(client, sales.email)

    response = await client.post(
        "/api/customers",
        json={"name": "无 CSRF"},
        headers={"Origin": "http://localhost:3000"},
    )

    assert response.status_code == 403


async def test_hr_cannot_create_customer(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "hr_ops")
    hr = await create_user(
        db_session, email="hr@test.dev", role_code="hr_ops", team_id=org["root"].id
    )
    headers = auth_headers(await login(client, hr.email))

    response = await client.post(
        "/api/customers", json={"name": "HR 客户"}, headers=headers
    )

    assert response.status_code == 403
