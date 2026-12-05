import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Team, User
from app.security.rbac import PermissionKey, ScopeType
from tests.helpers import create_role, create_team, create_user, grant_permission, login


@pytest_asyncio.fixture
async def org(db_session: AsyncSession) -> dict[str, Team]:
    root = await create_team(db_session, "销售部")
    east = await create_team(db_session, "华东组", root)
    north = await create_team(db_session, "华北组", root)
    return {"root": root, "east": east, "north": north}


async def create_customer(
    db: AsyncSession, name: str, owner: User, team: Team
) -> Customer:
    customer = Customer(
        name=name,
        owner_user_id=owner.id,
        team_id=team.id,
        status="active",
        version=1,
    )
    db.add(customer)
    await db.flush()
    return customer


async def visible_names(client: AsyncClient) -> set[str]:
    response = await client.get("/api/customers")
    assert response.status_code == 200
    return {item["name"] for item in response.json()}


async def test_customers_require_login(client: AsyncClient) -> None:
    response = await client.get("/api/customers")

    assert response.status_code == 401


async def test_sales_sees_only_own_customers(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    role = await create_role(db_session, "sales")
    await grant_permission(db_session, role, PermissionKey.CUSTOMER_READ, ScopeType.OWN)
    sales = await create_user(
        db_session, email="sales@test.dev", role_code="sales", team_id=org["east"].id
    )
    other = await create_user(
        db_session, email="other@test.dev", role_code="sales", team_id=org["north"].id
    )
    await create_customer(db_session, "我的客户", sales, org["east"])
    await create_customer(db_session, "别人的客户", other, org["north"])

    await login(client, sales.email)

    assert await visible_names(client) == {"我的客户"}


async def test_manager_sees_team_and_children(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    role = await create_role(db_session, "sales_manager")
    await grant_permission(
        db_session, role, PermissionKey.CUSTOMER_READ, ScopeType.TEAM_AND_CHILDREN
    )
    manager = await create_user(
        db_session,
        email="manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    east_user = await create_user(
        db_session, email="east@test.dev", role_code="sales", team_id=org["east"].id
    )
    north_user = await create_user(
        db_session, email="north@test.dev", role_code="sales", team_id=org["north"].id
    )
    shanghai = await create_team(db_session, "上海组", org["east"])
    shanghai_user = await create_user(
        db_session, email="shanghai@test.dev", role_code="sales", team_id=shanghai.id
    )
    await create_customer(db_session, "华东客户", east_user, org["east"])
    await create_customer(db_session, "华北客户", north_user, org["north"])
    await create_customer(db_session, "上海客户", shanghai_user, shanghai)
    await create_customer(db_session, "经理客户", manager, org["root"])

    await login(client, manager.email)

    assert await visible_names(client) == {"华东客户", "华北客户", "上海客户", "经理客户"}


async def test_team_scope_excludes_children(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    role = await create_role(db_session, "sales_manager")
    await grant_permission(db_session, role, PermissionKey.CUSTOMER_READ, ScopeType.TEAM)
    manager = await create_user(
        db_session,
        email="manager@test.dev",
        role_code="sales_manager",
        team_id=org["root"].id,
    )
    east_user = await create_user(
        db_session, email="east@test.dev", role_code="sales", team_id=org["east"].id
    )
    await create_customer(db_session, "总部客户", manager, org["root"])
    await create_customer(db_session, "华东客户", east_user, org["east"])

    await login(client, manager.email)

    assert await visible_names(client) == {"总部客户"}


async def test_hr_cannot_read_customers(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    hr = await create_user(
        db_session, email="hr@test.dev", role_code="hr_ops", team_id=org["root"].id
    )

    await login(client, hr.email)
    response = await client.get("/api/customers")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_admin_sees_all_customers(
    client: AsyncClient, db_session: AsyncSession, org: dict[str, Team]
) -> None:
    role = await create_role(db_session, "admin")
    await grant_permission(db_session, role, PermissionKey.CUSTOMER_READ, ScopeType.ALL)
    admin = await create_user(
        db_session, email="admin@test.dev", role_code="admin", team_id=org["root"].id
    )
    east_user = await create_user(
        db_session, email="east@test.dev", role_code="sales", team_id=org["east"].id
    )
    north_user = await create_user(
        db_session, email="north@test.dev", role_code="sales", team_id=org["north"].id
    )
    await create_customer(db_session, "华东客户", east_user, org["east"])
    await create_customer(db_session, "华北客户", north_user, org["north"])

    await login(client, admin.email)

    assert await visible_names(client) == {"华东客户", "华北客户"}
