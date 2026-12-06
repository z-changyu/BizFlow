"""Login, current-user and logout endpoints."""

from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_csrf
from app.core.config import settings
from app.db.session import get_session
from app.models import Role, User
from app.schemas.auth import AuthResponse, LoginRequest, LogoutResponse, UserOut
from app.security.csrf import csrf_token_for, origin_allowed
from app.security.passwords import hash_password, password_needs_rehash, verify_password
from app.security.principal import CurrentUser
from app.security.sessions import create_session, revoke_session
from app.services.audit import write_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(user: User, role_code: str) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        role_code=role_code,
        team_id=user.team_id,
    )


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=cast(
            Literal["lax", "strict", "none"],
            settings.session_cookie_samesite,
        ),
        path="/",
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_session),
) -> AuthResponse:
    if not origin_allowed(request.headers.get("origin"), request.headers.get("referer")):
        raise HTTPException(status_code=403, detail="请求来源不被允许")

    email = str(payload.email).strip().lower()
    stmt = select(User, Role).join(Role, Role.id == User.role_id).where(User.email == email)
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    user, role = row
    if user.status != "active" or not verify_password(user.password_hash, payload.password):
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    session_row, token = await create_session(
        db, user_id=user.id, ttl_seconds=settings.session_ttl_seconds
    )
    await write_audit(
        db,
        actor_user_id=user.id,
        action="auth.login",
        entity_type="user_session",
        entity_id=session_row.id,
        after_snapshot={"email": user.email},
    )
    await db.commit()

    _set_session_cookie(response, token)
    return AuthResponse(
        user=_user_out(user, role.role_code),
        csrf_token=csrf_token_for(token),
    )


@router.get("/me", response_model=AuthResponse)
async def me(current: CurrentUser = Depends(get_current_user)) -> AuthResponse:
    return AuthResponse(
        user=UserOut(
            id=current.id,
            email=current.email,
            name=current.name,
            role_code=current.role_code,
            team_id=current.team_id,
        ),
        csrf_token=csrf_token_for(current.session_token),
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    response: Response,
    current: CurrentUser = Depends(require_csrf),
    db: AsyncSession = Depends(get_session),
) -> LogoutResponse:
    revoked = await revoke_session(db, current.session_id)
    if revoked:
        await write_audit(
            db,
            actor_user_id=current.id,
            action="auth.logout",
            entity_type="user_session",
            entity_id=current.session_id,
        )
        await db.commit()
    response.delete_cookie(settings.session_cookie_name, path="/")
    return LogoutResponse()
