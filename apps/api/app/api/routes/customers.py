"""Customer CRUD, scoped by the caller's data range."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.domain.enums import CustomerStatus
from app.domain.errors import FieldGroupValidationError, VersionConflictError
from app.models import Customer
from app.schemas.customer import CustomerCreate, CustomerOut, CustomerUpdate
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_customer
from app.services.audit import write_audit

router = APIRouter(prefix="/customers", tags=["customers"])
customer_read = require_permission(PermissionKey.CUSTOMER_READ)
customer_write = require_permission(PermissionKey.CUSTOMER_WRITE, csrf=True)


@router.get("", response_model=list[CustomerOut])
async def list_customers(
    q: str | None = Query(None, max_length=100),
    status: CustomerStatus | None = Query(None),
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
    if q:
        stmt = stmt.where(Customer.name.ilike(f"%{q}%"))
    if status is not None:
        stmt = stmt.where(Customer.status == status.value)
    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=CustomerOut, status_code=201)
async def create_customer(
    payload: CustomerCreate,
    principal: Principal = Depends(customer_write),
    db: AsyncSession = Depends(get_session),
) -> Customer:
    customer = Customer(
        name=payload.name,
        industry=payload.industry,
        region=payload.region,
        owner_user_id=principal.user.id,
        team_id=principal.user.team_id,
        status=CustomerStatus.ACTIVE.value,
        version=1,
    )
    db.add(customer)
    await db.flush()
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="customer.create",
        entity_type="customer",
        entity_id=customer.id,
        after_snapshot={
            "name": customer.name,
            "industry": customer.industry,
            "region": customer.region,
        },
    )
    await db.commit()
    return customer


@router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer(
    customer_id: uuid.UUID,
    principal: Principal = Depends(customer_read),
    db: AsyncSession = Depends(get_session),
) -> Customer:
    return await get_scoped_customer(db, customer_id, principal)


@router.patch("/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: uuid.UUID,
    payload: CustomerUpdate,
    principal: Principal = Depends(customer_write),
    db: AsyncSession = Depends(get_session),
) -> Customer:
    customer = await get_scoped_customer(db, customer_id, principal)
    if customer.version != payload.base_version:
        raise VersionConflictError("客户版本已变化，请重新加载后再提交")

    updates = payload.model_dump(exclude_unset=True, exclude={"base_version"})
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value
    if not updates:
        raise FieldGroupValidationError("没有需要更新的字段")

    before = {key: getattr(customer, key) for key in updates}
    stmt = (
        update(Customer)
        .where(Customer.id == customer.id, Customer.version == payload.base_version)
        .values(**updates, version=Customer.version + 1)
    )
    result = await db.execute(stmt)
    if getattr(result, "rowcount", 0) != 1:
        raise VersionConflictError("客户版本已变化，请重新加载后再提交")

    await db.refresh(customer)
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="customer.update",
        entity_type="customer",
        entity_id=customer.id,
        before_snapshot=before,
        after_snapshot=updates,
    )
    await db.commit()
    return customer
