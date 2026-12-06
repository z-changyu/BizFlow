"""Idempotent demo seed for local development.

Run from ``apps/api``::

    ../../.venv/bin/python -m app.scripts.seed

Roles, teams, users, permissions and role scopes are created or updated only when
needed; rerunning the script is safe. Passwords are printed once for newly created
users and never overwritten.
"""

import asyncio
import sys
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Customer, Permission, Role, RolePermission, Team, User
from app.security.passwords import hash_password
from app.security.rbac import PERMISSION_DESCRIPTIONS, ROLE_PERMISSIONS

ROLES = {
    "sales": "商务人员",
    "sales_manager": "商务负责人",
    "hr_ops": "HR / 商务运营",
    "admin": "管理员",
}

TEAMS = (
    ("销售部", None),
    ("华东组", "销售部"),
    ("华北组", "销售部"),
)


@dataclass(frozen=True)
class SeedUser:
    email: str
    name: str
    role_code: str
    team_name: str
    password: str


USERS = (
    SeedUser("admin@bizflow.dev", "系统管理员", "admin", "销售部", "Admin123!"),
    SeedUser("manager@bizflow.dev", "王经理", "sales_manager", "销售部", "Manager123!"),
    SeedUser("sales@bizflow.dev", "李销售", "sales", "华东组", "Sales123!"),
    SeedUser("sales2@bizflow.dev", "赵销售", "sales", "华北组", "Sales123!"),
    SeedUser("hr@bizflow.dev", "陈运营", "hr_ops", "销售部", "Hr123!"),
)


@dataclass(frozen=True)
class SeedCustomer:
    name: str
    owner_email: str
    team_name: str


CUSTOMERS = (
    SeedCustomer("华东制造", "sales@bizflow.dev", "华东组"),
    SeedCustomer("华北能源", "sales2@bizflow.dev", "华北组"),
    SeedCustomer("总部客户", "manager@bizflow.dev", "销售部"),
)


async def get_or_create_role(db: AsyncSession, code: str, name: str) -> tuple[Role, bool]:
    role = (await db.execute(select(Role).where(Role.role_code == code))).scalar_one_or_none()
    if role is not None:
        return role, False
    role = Role(role_code=code, name=name)
    db.add(role)
    await db.flush()
    return role, True


async def get_or_create_team(
    db: AsyncSession, name: str, parent: Team | None
) -> tuple[Team, bool]:
    stmt = select(Team).where(Team.name == name)
    stmt = stmt.where(
        Team.parent_team_id.is_(None) if parent is None else Team.parent_team_id == parent.id
    )
    team = (await db.execute(stmt)).scalar_one_or_none()
    if team is not None:
        return team, False
    team = Team(name=name, parent_team_id=parent.id if parent is not None else None)
    db.add(team)
    await db.flush()
    return team, True


async def get_or_create_user(
    db: AsyncSession, spec: SeedUser, role: Role, team: Team
) -> tuple[User, bool]:
    user = (await db.execute(select(User).where(User.email == spec.email))).scalar_one_or_none()
    if user is not None:
        return user, False
    user = User(
        email=spec.email,
        password_hash=hash_password(spec.password),
        name=spec.name,
        role_id=role.id,
        team_id=team.id,
        status="active",
    )
    db.add(user)
    await db.flush()
    return user, True


async def get_or_create_customer(
    db: AsyncSession, spec: SeedCustomer, owner: User, team: Team
) -> tuple[Customer, bool]:
    customer = (
        await db.execute(
            select(Customer).where(
                Customer.name == spec.name,
                Customer.owner_user_id == owner.id,
            )
        )
    ).scalar_one_or_none()
    if customer is not None:
        return customer, False
    customer = Customer(
        name=spec.name,
        owner_user_id=owner.id,
        team_id=team.id,
        status="active",
        version=1,
    )
    db.add(customer)
    await db.flush()
    return customer, True


async def get_or_create_permission(
    db: AsyncSession, key: str, description: str
) -> tuple[Permission, bool]:
    permission = (
        await db.execute(select(Permission).where(Permission.permission_key == key))
    ).scalar_one_or_none()
    if permission is not None:
        return permission, False
    permission = Permission(permission_key=key, description=description)
    db.add(permission)
    await db.flush()
    return permission, True


async def upsert_role_permission(
    db: AsyncSession, role: Role, key: str, scope: str
) -> str:
    row = await db.get(RolePermission, (role.id, key))
    if row is None:
        db.add(RolePermission(role_id=role.id, permission_key=key, scope_type=scope))
        await db.flush()
        return "created"
    if row.scope_type != scope:
        row.scope_type = scope
        return "updated"
    return "unchanged"


async def seed() -> int:
    if settings.app_env == "production":
        print("refusing to seed a production database; set APP_ENV=local", file=sys.stderr)
        return 1

    async with SessionLocal() as db:
        roles: dict[str, Role] = {}
        for code, name in ROLES.items():
            role, created = await get_or_create_role(db, code, name)
            roles[code] = role
            print(("created" if created else "exists "), "role", code)

        teams: dict[str, Team] = {}
        for name, parent_name in TEAMS:
            parent = teams.get(parent_name) if parent_name else None
            team, created = await get_or_create_team(db, name, parent)
            teams[name] = team
            print(("created" if created else "exists "), "team", name)

        users: dict[str, User] = {}
        for spec in USERS:
            user, created = await get_or_create_user(
                db, spec, roles[spec.role_code], teams[spec.team_name]
            )
            users[spec.email] = user
            if created:
                print("created", "user", spec.email, "password", spec.password)
            else:
                print("exists ", "user", spec.email)

        for customer_spec in CUSTOMERS:
            owner = users[customer_spec.owner_email]
            team = teams[customer_spec.team_name]
            customer_row, created = await get_or_create_customer(
                db, customer_spec, owner, team
            )
            print(
                ("created" if created else "exists "),
                "customer",
                customer_row.name,
            )

        permission_created = 0
        for key, description in PERMISSION_DESCRIPTIONS.items():
            _, created = await get_or_create_permission(db, str(key), description)
            permission_created += int(created)
        print(
            "permissions:",
            permission_created,
            "created,",
            len(PERMISSION_DESCRIPTIONS) - permission_created,
            "existing",
        )

        counts = {"created": 0, "updated": 0, "unchanged": 0}
        for role_code, mapping in ROLE_PERMISSIONS.items():
            role = roles[role_code]
            for key, scope in mapping.items():
                result = await upsert_role_permission(db, role, str(key), str(scope))
                counts[result] += 1
        print(
            "role_permissions:",
            counts["created"],
            "created,",
            counts["updated"],
            "updated,",
            counts["unchanged"],
            "unchanged",
        )

        manager = users["manager@bizflow.dev"]
        root = teams["销售部"]
        if root.manager_user_id != manager.id:
            root.manager_user_id = manager.id
            print("updated", "team manager", root.name, "->", manager.email)

        await db.commit()

    print("seed complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(seed()))
