"""Admin team and audit API tests."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Team
from tests.helpers import auth_headers, create_user, login, seed_role


async def test_admin_team_crud_and_audit(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "admin")
    admin = await create_user(
        db_session,
        email="admin-team@test.dev",
        role_code="admin",
        team_id=org["root"].id,
    )
    headers = auth_headers(await login(client, admin.email))

    created = await client.post(
        "/api/teams",
        json={"name": "华南组", "parent_team_id": str(org["root"].id)},
        headers=headers,
    )
    assert created.status_code == 201
    team_id = created.json()["id"]
    assert created.json()["name"] == "华南组"

    listed = await client.get("/api/teams", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == team_id for item in listed.json())

    updated = await client.patch(
        f"/api/teams/{team_id}",
        json={"name": "华南大区"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "华南大区"

    await seed_role(db_session, "sales")
    await create_user(
        db_session,
        email="team-member@test.dev",
        role_code="sales",
        team_id=team_id,
    )
    blocked = await client.delete(f"/api/teams/{team_id}", headers=headers)
    assert blocked.status_code == 409

    audit = await client.get(
        "/api/audit-logs?action=team.create", headers=headers
    )
    assert audit.status_code == 200
    assert any(item["action"] == "team.create" for item in audit.json())


async def test_non_admin_cannot_manage_teams(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "sales")
    sales = await create_user(
        db_session,
        email="sales-team@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    headers = auth_headers(await login(client, sales.email))

    assert (await client.get("/api/teams", headers=headers)).status_code == 403
    assert (
        await client.post(
            "/api/teams", json={"name": "越权团队"}, headers=headers
        )
    ).status_code == 403
