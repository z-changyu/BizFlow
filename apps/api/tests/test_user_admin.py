"""Admin role/team change audit tests."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Team
from tests.helpers import auth_headers, create_user, login, seed_role


async def test_admin_updates_role_and_team_with_audit(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    await seed_role(db_session, "admin")
    admin = await create_user(
        db_session,
        email="admin-role@test.dev",
        role_code="admin",
        team_id=org["root"].id,
    )
    await seed_role(db_session, "sales")
    await seed_role(db_session, "sales_manager")
    sales = await create_user(
        db_session,
        email="sales-role@test.dev",
        role_code="sales",
        team_id=org["east"].id,
    )
    headers = auth_headers(await login(client, admin.email))

    response = await client.patch(
        f"/api/users/{sales.id}",
        json={
            "role_code": "sales_manager",
            "team_id": str(org["north"].id),
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["role_code"] == "sales_manager"
    assert response.json()["team_id"] == str(org["north"].id)

    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "user.role_team.update",
            AuditLog.entity_id == sales.id,
        )
    )
    assert audit is not None
    assert audit.before_snapshot["role_code"] == "sales"
    assert audit.after_snapshot["role_code"] == "sales_manager"

    sales_headers = auth_headers(await login(client, sales.email))
    forbidden = await client.patch(
        f"/api/users/{admin.id}",
        json={"role_code": "sales"},
        headers=sales_headers,
    )
    assert forbidden.status_code == 403
