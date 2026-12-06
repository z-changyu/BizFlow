"""Read-only audit log endpoint for administrators."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import AuditLog, User
from app.schemas.audit import AuditLogOut
from app.security.principal import Principal
from app.security.rbac import PermissionKey

router = APIRouter(prefix="/audit-logs", tags=["admin"])
audit_read = require_permission(PermissionKey.AUDIT_READ)


@router.get("", response_model=list[AuditLogOut])
async def list_audit_logs(
    action: str | None = Query(None, max_length=80),
    entity_type: str | None = Query(None, max_length=60),
    actor_user_id: uuid.UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(audit_read),
    db: AsyncSession = Depends(get_session),
) -> list[AuditLogOut]:
    stmt = (
        select(AuditLog, User.name.label("actor_name"))
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
        .limit(limit)
        .offset(offset)
    )
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    rows = (await db.execute(stmt)).all()
    result = []
    for audit, actor_name in rows:
        item = AuditLogOut.model_validate(audit)
        item.actor_name = actor_name
        result.append(item)
    return result
