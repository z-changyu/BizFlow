"""Read-only customer list, scoped by the caller's data range."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import Customer
from app.schemas.customer import CustomerOut
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter

router = APIRouter(prefix="/customers", tags=["customers"])
customer_read = require_permission(PermissionKey.CUSTOMER_READ)


@router.get("", response_model=list[CustomerOut])
async def list_customers(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(customer_read),
    db: AsyncSession = Depends(get_session),
) -> list[Customer]:
    stmt = (
        select(Customer)
        .order_by(Customer.created_at.desc(), Customer.id)
        .limit(limit)
        .offset(offset)
    )
    predicate = build_scope_filter(
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    return list((await db.execute(stmt)).scalars().all())
