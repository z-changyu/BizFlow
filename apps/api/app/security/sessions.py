"""Opaque session tokens: the cookie carries the token, the database its hash."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserSession

TOKEN_BYTES = 32


def new_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_session(
    db: AsyncSession, *, user_id: uuid.UUID, ttl_seconds: int
) -> tuple[UserSession, str]:
    token = new_session_token()
    row = UserSession(
        user_id=user_id,
        session_hash=hash_session_token(token),
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
    )
    db.add(row)
    await db.flush()
    return row, token


async def revoke_session(db: AsyncSession, session_id: uuid.UUID) -> bool:
    row = await db.get(UserSession, session_id)
    if row is None or row.revoked_at is not None:
        return False
    row.revoked_at = datetime.now(UTC)
    return True
