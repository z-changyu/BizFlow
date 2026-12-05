"""Read and mark in-app notifications for the current user."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_csrf
from app.db.session import get_session
from app.domain.errors import EntityNotFoundError
from app.models import Notification
from app.schemas.notification import NotificationOut, UnreadCountOut
from app.security.principal import CurrentUser

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[Notification]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == current.id)
        .order_by(Notification.created_at.desc(), Notification.id)
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return list((await db.execute(stmt)).scalars().all())


@router.get("/unread-count", response_model=UnreadCountOut)
async def unread_count(
    current: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> UnreadCountOut:
    count = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == current.id,
            Notification.read_at.is_(None),
        )
    )
    return UnreadCountOut(count=count or 0)


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    notification_id: uuid.UUID,
    current: CurrentUser = Depends(require_csrf),
    db: AsyncSession = Depends(get_session),
) -> Notification:
    notification = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == current.id,
            )
        )
    ).scalar_one_or_none()
    if notification is None:
        raise EntityNotFoundError("通知不存在")
    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        await db.commit()
    return notification


@router.post("/read-all", response_model=UnreadCountOut)
async def mark_all_read(
    current: CurrentUser = Depends(require_csrf),
    db: AsyncSession = Depends(get_session),
) -> UnreadCountOut:
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current.id,
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()
    return UnreadCountOut(count=0)
