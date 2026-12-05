"""Users visible to the caller for task assignment."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import Role, User
from app.schemas.user import UserSummary
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter

router = APIRouter(prefix="/users", tags=["users"])
task_assign = require_permission(PermissionKey.TASK_ASSIGN)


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
    return [
        UserSummary(
            id=user.id,
            name=user.name,
            email=user.email,
            role_code=role.role_code,
            team_id=user.team_id,
        )
        for user, role in rows
    ]
