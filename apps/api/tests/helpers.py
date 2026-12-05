import uuid

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    Customer,
    Opportunity,
    Permission,
    Role,
    RolePermission,
    Team,
    User,
    UserSession,
)
from app.security.passwords import hash_password
from app.security.principal import CurrentUser, Principal
from app.security.rbac import ROLE_PERMISSIONS, PermissionKey, ScopeType

ORIGIN = {"Origin": "http://localhost:3000"}


async def create_role(db: AsyncSession, code: str = "sales") -> Role:
    role = (await db.execute(select(Role).where(Role.role_code == code))).scalar_one_or_none()
    if role is None:
        role = Role(role_code=code, name=code)
        db.add(role)
        await db.flush()
    return role


async def create_team(db: AsyncSession, name: str, parent: Team | None = None) -> Team:
    team = Team(name=name, parent_team_id=parent.id if parent is not None else None)
    db.add(team)
    await db.flush()
    return team


async def create_user(
    db: AsyncSession,
    *,
    email: str = "sales@example.com",
    password: str = "Secret123!",
    role_code: str = "sales",
    status: str = "active",
    team_id: uuid.UUID | None = None,
) -> User:
    role = await create_role(db, role_code)
    user = User(
        email=email,
        password_hash=hash_password(password),
        name="Test User",
        role_id=role.id,
        team_id=team_id,
        status=status,
    )
    db.add(user)
    await db.flush()
    return user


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


async def create_opportunity(
    db: AsyncSession,
    customer: Customer,
    owner: User,
    team: Team,
    *,
    name: str = "测试商机",
) -> Opportunity:
    opportunity = Opportunity(
        customer_id=customer.id,
        name=name,
        owner_user_id=owner.id,
        team_id=team.id,
        stage_code="initial_contact",
        status="open",
        amount_mode="unknown",
        expected_close_precision="unknown",
        version=1,
    )
    db.add(opportunity)
    await db.flush()
    return opportunity


def make_principal(user: User, role: Role, scope: ScopeType | str) -> Principal:
    current = CurrentUser(
        id=user.id,
        email=user.email,
        name=user.name,
        role_id=role.id,
        role_code=role.role_code,
        team_id=user.team_id,
        session_id=uuid.uuid4(),
        session_token="test-token",
    )
    return Principal(user=current, scope_type=str(scope))


async def grant_permission(
    db: AsyncSession,
    role: Role,
    key: PermissionKey | str,
    scope: ScopeType | str,
) -> None:
    permission_key = str(key)
    permission = (
        await db.execute(
            select(Permission).where(Permission.permission_key == permission_key)
        )
    ).scalar_one_or_none()
    if permission is None:
        permission = Permission(permission_key=permission_key, description=permission_key)
        db.add(permission)
        await db.flush()
    db.add(
        RolePermission(
            role_id=role.id,
            permission_key=permission_key,
            scope_type=str(scope),
        )
    )
    await db.flush()


async def login(client: AsyncClient, email: str, password: str = "Secret123!") -> Response:
    return await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers=ORIGIN,
    )


def auth_headers(login_response: Response) -> dict[str, str]:
    token = login_response.json()["csrf_token"]
    return {**ORIGIN, settings.csrf_header_name: token}


async def get_session_row(db: AsyncSession, user_id: uuid.UUID) -> UserSession:
    stmt = select(UserSession).where(UserSession.user_id == user_id)
    return (await db.execute(stmt)).scalar_one()


async def seed_role(db: AsyncSession, code: str) -> Role:
    role = await create_role(db, code)
    for key, scope in ROLE_PERMISSIONS.get(code, {}).items():
        await grant_permission(db, role, key, scope)
    return role
