"""Shared FastAPI dependencies for authentication, permissions and CSRF."""

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.models import Role, RolePermission, User, UserSession
from app.security.csrf import origin_allowed, verify_csrf_token
from app.security.principal import CurrentUser, Principal
from app.security.rbac import PermissionKey
from app.security.sessions import hash_session_token


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="未登录或会话已失效")


async def get_current_user(
    request: Request, db: AsyncSession = Depends(get_session)
) -> CurrentUser:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise _unauthorized()

    stmt = (
        select(UserSession, User, Role)
        .join(User, User.id == UserSession.user_id)
        .join(Role, Role.id == User.role_id)
        .where(
            UserSession.session_hash == hash_session_token(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > func.now(),
            User.status == "active",
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise _unauthorized()

    user_session, user, role = row
    return CurrentUser(
        id=user.id,
        email=user.email,
        name=user.name,
        role_id=role.id,
        role_code=role.role_code,
        team_id=user.team_id,
        session_id=user_session.id,
        session_token=token,
    )


async def require_csrf(
    request: Request, current: CurrentUser = Depends(get_current_user)
) -> CurrentUser:
    if not origin_allowed(request.headers.get("origin"), request.headers.get("referer")):
        raise HTTPException(status_code=403, detail="请求来源不被允许")
    if not verify_csrf_token(
        current.session_token, request.headers.get(settings.csrf_header_name)
    ):
        raise HTTPException(status_code=403, detail="CSRF 校验失败")
    return current


def require_permission(permission: PermissionKey | str, *, csrf: bool = False):
    key = str(permission)

    async def dependency(
        current: CurrentUser = Depends(require_csrf if csrf else get_current_user),
        db: AsyncSession = Depends(get_session),
    ) -> Principal:
        row = await db.get(RolePermission, (current.role_id, key))
        if row is None:
            raise HTTPException(status_code=403, detail="没有执行该操作的权限")
        return Principal(user=current, scope_type=row.scope_type)

    return dependency


def require_any_permission(
    *permissions: PermissionKey | str, csrf: bool = False
):
    """Allow the caller when any one of the permissions is granted.

    Used by read-only aggregate views that business roles reach through their
    business permission while HR reaches through ``dashboard:read``. The
    returned principal carries the scope of the permission that matched, so
    downstream scope filtering still applies.
    """
    keys = [str(item) for item in permissions]

    async def dependency(
        current: CurrentUser = Depends(require_csrf if csrf else get_current_user),
        db: AsyncSession = Depends(get_session),
    ) -> Principal:
        for key in keys:
            row = await db.get(RolePermission, (current.role_id, key))
            if row is not None:
                return Principal(user=current, scope_type=row.scope_type)
        raise HTTPException(status_code=403, detail="没有执行该操作的权限")

    return dependency
