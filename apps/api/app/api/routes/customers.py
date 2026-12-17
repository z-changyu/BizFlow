"""Customer CRUD, scoped by the caller's data range."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.domain.enums import CustomerStatus
from app.domain.errors import FieldGroupValidationError, VersionConflictError
from app.models import Contact, Customer, FollowupTask, Opportunity, Visit
from app.schemas.customer import CustomerCreate, CustomerOut, CustomerUpdate
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_customer
from app.services.audit import write_audit
from app.services.pagination import paginate

router = APIRouter(prefix="/customers", tags=["customers"])
customer_read = require_permission(PermissionKey.CUSTOMER_READ)
customer_write = require_permission(PermissionKey.CUSTOMER_WRITE, csrf=True)


@router.get("", response_model=list[CustomerOut])
async def list_customers(
    response: Response,
    q: str | None = Query(None, max_length=100),
    status: CustomerStatus | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(customer_read),
    db: AsyncSession = Depends(get_session),
) -> list[Customer]:
    stmt = select(Customer).where(Customer.deleted_at.is_(None)).order_by(
        Customer.created_at.desc(), Customer.id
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
    return await paginate(
        db, stmt, limit=limit, offset=offset, response=response
    )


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


@router.delete("/{customer_id}", status_code=204)
async def delete_customer(
    customer_id: uuid.UUID,
    principal: Principal = Depends(customer_write),
    db: AsyncSession = Depends(get_session),
) -> Response:
    customer = await get_scoped_customer(db, customer_id, principal)
    now = datetime.now(UTC)
    contact_count = await db.scalar(
        select(func.count())
        .select_from(Contact)
        .where(Contact.customer_id == customer.id, Contact.deleted_at.is_(None))
    )
    visit_count = await db.scalar(
        select(func.count())
        .select_from(Visit)
        .where(Visit.customer_id == customer.id, Visit.deleted_at.is_(None))
    )
    opportunity_count = await db.scalar(
        select(func.count())
        .select_from(Opportunity)
        .where(
            Opportunity.customer_id == customer.id,
            Opportunity.deleted_at.is_(None),
        )
    )
    await db.execute(
        update(Contact)
        .where(Contact.customer_id == customer.id)
        .values(deleted_at=now, deleted_by=principal.user.id)
    )
    await db.execute(
        update(Visit)
        .where(Visit.customer_id == customer.id)
        .values(deleted_at=now, deleted_by=principal.user.id)
    )
    await db.execute(
        update(Opportunity)
        .where(Opportunity.customer_id == customer.id)
        .values(deleted_at=now, deleted_by=principal.user.id)
    )
    await db.execute(
        update(FollowupTask)
        .where(
            or_(
                FollowupTask.opportunity_id.in_(
                    select(Opportunity.id).where(
                        Opportunity.customer_id == customer.id
                    )
                ),
                FollowupTask.visit_id.in_(
                    select(Visit.id).where(Visit.customer_id == customer.id)
                ),
            ),
            FollowupTask.status == "open",
        )
        .values(status="cancelled")
    )
    customer.deleted_at = now
    customer.deleted_by = principal.user.id
    customer.status = "inactive"
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="customer.delete",
        entity_type="customer",
        entity_id=customer.id,
        before_snapshot={
            "name": customer.name,
            "contacts": int(contact_count or 0),
            "visits": int(visit_count or 0),
            "opportunities": int(opportunity_count or 0),
        },
    )
    await db.commit()
    return Response(status_code=204)
