"""Users visible to the caller for task assignment and admin role changes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import Role, Team, User
from app.schemas.user import UserAdminUpdate, UserSummary
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.audit import write_audit

router = APIRouter(prefix="/users", tags=["users"])
task_assign = require_permission(PermissionKey.TASK_ASSIGN)
user_manage = require_permission(PermissionKey.USER_MANAGE, csrf=True)


def _summary(user: User, role: Role) -> UserSummary:
    return UserSummary(
        id=user.id,
        name=user.name,
        email=user.email,
        role_code=role.role_code,
        team_id=user.team_id,
    )


@router.get("", response_model=list[UserSummary])
async def list_users(
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(task_assign),
    db: AsyncSession = Depends(get_session),
) -> list[UserSummary]:
    stmt = (
        select(User, Role)
        .join(Role, Role.id == User.role_id)
        .where(User.status == "active")
        .order_by(User.name, User.id)
        .limit(limit)
        .offset(offset)
    )
    predicate = build_scope_filter(
        owner_column=User.id,
        team_column=User.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    rows = (await db.execute(stmt)).all()
    return [_summary(user, role) for user, role in rows]


@router.patch("/{user_id}", response_model=UserSummary)
async def update_user_admin(
    user_id: uuid.UUID,
    payload: UserAdminUpdate,
    principal: Principal = Depends(user_manage),
    db: AsyncSession = Depends(get_session),
) -> UserSummary:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    role = await db.get(Role, user.role_id)
    if role is None:
        raise HTTPException(status_code=422, detail="用户角色不存在")

    before = {
        "role_code": role.role_code,
        "team_id": str(user.team_id) if user.team_id else None,
    }
    if payload.role_code is not None:
        new_role = (
            await db.execute(
                select(Role).where(Role.role_code == payload.role_code)
            )
        ).scalar_one_or_none()
        if new_role is None:
            raise HTTPException(status_code=422, detail="角色不存在")
        user.role_id = new_role.id
        role = new_role
    if "team_id" in payload.model_fields_set:
        if payload.team_id is not None:
            team = await db.get(Team, payload.team_id)
            if team is None:
                raise HTTPException(status_code=422, detail="团队不存在")
        user.team_id = payload.team_id

    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="user.role_team.update",
        entity_type="user",
        entity_id=user.id,
        before_snapshot=before,
        after_snapshot={
            "role_code": role.role_code,
            "team_id": str(user.team_id) if user.team_id else None,
        },
    )
    await db.commit()
    return _summary(user, role)
