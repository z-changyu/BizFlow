import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import AuditLog, Role, User, UserSession
from app.security.passwords import hash_password
from app.security.sessions import hash_session_token

ORIGIN = {"Origin": "http://localhost:3000"}


async def create_role(db: AsyncSession, code: str = "sales") -> Role:
    role = (await db.execute(select(Role).where(Role.role_code == code))).scalar_one_or_none()
    if role is None:
        role = Role(role_code=code, name=code)
        db.add(role)
        await db.flush()
    return role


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


async def login(
    client: AsyncClient, email: str, password: str = "Secret123!"
) -> Response:
    return await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers=ORIGIN,
    )


async def get_session_row(db: AsyncSession, user_id: uuid.UUID) -> UserSession:
    stmt = select(UserSession).where(UserSession.user_id == user_id)
    return (await db.execute(stmt)).scalar_one()


async def test_login_sets_cookie_and_stores_hash(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)

    response = await login(client, user.email)

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == user.email
    assert body["user"]["role_code"] == "sales"
    assert body["csrf_token"]

    cookie = client.cookies.get(settings.session_cookie_name)
    assert cookie
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "samesite=lax" in response.headers["set-cookie"].lower()

    stored = await get_session_row(db_session, user.id)
    assert stored.session_hash == hash_session_token(cookie)
    assert stored.session_hash != cookie

    audit = (
        await db_session.execute(select(AuditLog).where(AuditLog.action == "auth.login"))
    ).scalar_one()
    assert audit.actor_user_id == user.id
    assert audit.request_id


async def test_me_returns_user_and_reuses_csrf(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    login_response = await login(client, user.email)
    csrf_token = login_response.json()["csrf_token"]

    response = await client.get("/api/auth/me")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == user.email
    assert body["csrf_token"] == csrf_token


async def test_me_without_cookie_is_unauthenticated(client: AsyncClient):
    response = await client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


async def test_login_rejects_wrong_password(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)

    response = await login(client, user.email, "wrong-password")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


async def test_login_rejects_unknown_email(client: AsyncClient):
    response = await login(client, "nobody@example.com")

    assert response.status_code == 401


async def test_login_rejects_disabled_user(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session, status="disabled")

    response = await login(client, user.email)

    assert response.status_code == 401


async def test_login_rejects_bad_origin(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)

    response = await client.post(
        "/api/auth/login",
        json={"email": user.email, "password": "Secret123!"},
        headers={"Origin": "http://evil.example"},
    )

    assert response.status_code == 403


async def test_login_validates_email(client: AsyncClient):
    response = await client.post(
        "/api/auth/login",
        json={"email": "not-an-email", "password": "x"},
        headers=ORIGIN,
    )

    assert response.status_code == 422


async def test_logout_requires_csrf(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    await login(client, user.email)

    response = await client.post("/api/auth/logout", headers=ORIGIN)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


async def test_logout_rejects_wrong_csrf(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    await login(client, user.email)

    response = await client.post(
        "/api/auth/logout",
        headers={**ORIGIN, settings.csrf_header_name: "wrong-token"},
    )

    assert response.status_code == 403


async def test_logout_rejects_bad_origin(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    login_response = await login(client, user.email)
    csrf_token = login_response.json()["csrf_token"]

    response = await client.post(
        "/api/auth/logout",
        headers={"Origin": "http://evil.example", settings.csrf_header_name: csrf_token},
    )

    assert response.status_code == 403


async def test_logout_revokes_session(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    login_response = await login(client, user.email)
    csrf_token = login_response.json()["csrf_token"]

    response = await client.post(
        "/api/auth/logout",
        headers={**ORIGIN, settings.csrf_header_name: csrf_token},
    )

    assert response.status_code == 200
    stored = await get_session_row(db_session, user.id)
    assert stored.revoked_at is not None

    me = await client.get("/api/auth/me")
    assert me.status_code == 401

    audit = (
        await db_session.execute(select(AuditLog).where(AuditLog.action == "auth.logout"))
    ).scalar_one()
    assert audit.actor_user_id == user.id


async def test_expired_session_is_rejected(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    await login(client, user.email)

    stored = await get_session_row(db_session, user.id)
    stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()

    response = await client.get("/api/auth/me")

    assert response.status_code == 401


async def test_revoked_session_is_rejected(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session)
    await login(client, user.email)

    stored = await get_session_row(db_session, user.id)
    stored.revoked_at = datetime.now(UTC)
    await db_session.commit()

    response = await client.get("/api/auth/me")

    assert response.status_code == 401
