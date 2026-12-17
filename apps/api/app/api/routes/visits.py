"""Visit CRUD, scoped by owner and team."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.domain.enums import VisitMethod, VisitPurpose, VisitStatus
from app.domain.errors import FieldGroupValidationError
from app.models import Visit
from app.schemas.visit import VisitCreate, VisitOut, VisitUpdate
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import (
    get_scoped_contact,
    get_scoped_customer,
    get_scoped_opportunity,
    get_scoped_visit,
)
from app.services.audit import write_audit
from app.services.pagination import paginate

router = APIRouter(prefix="/visits", tags=["visits"])
visit_read = require_permission(PermissionKey.VISIT_READ)
visit_write = require_permission(PermissionKey.VISIT_WRITE, csrf=True)


@router.get("", response_model=list[VisitOut])
async def list_visits(
    response: Response,
    customer_id: uuid.UUID | None = Query(None),
    opportunity_id: uuid.UUID | None = Query(None),
    purpose: VisitPurpose | None = Query(None),
    method: VisitMethod | None = Query(None),
    status: VisitStatus | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(visit_read),
    db: AsyncSession = Depends(get_session),
) -> list[Visit]:
    stmt = (
        select(Visit)
        .where(Visit.deleted_at.is_(None))
        .order_by(Visit.visit_at.desc(), Visit.id)
    )
    predicate = build_scope_filter(
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    if customer_id is not None:
        stmt = stmt.where(Visit.customer_id == customer_id)
    if opportunity_id is not None:
        stmt = stmt.where(Visit.opportunity_id == opportunity_id)
    if purpose is not None:
        stmt = stmt.where(Visit.purpose == purpose.value)
    if method is not None:
        stmt = stmt.where(Visit.method == method.value)
    if status is not None:
        stmt = stmt.where(Visit.status == status.value)
    return await paginate(
        db, stmt, limit=limit, offset=offset, response=response
    )


@router.post("", response_model=VisitOut, status_code=201)
async def create_visit(
    payload: VisitCreate,
    principal: Principal = Depends(visit_write),
    db: AsyncSession = Depends(get_session),
) -> Visit:
    customer = await get_scoped_customer(db, payload.customer_id, principal)
    if payload.primary_contact_id is not None:
        contact = await get_scoped_contact(db, payload.primary_contact_id, principal)
        if contact.customer_id != customer.id:
            raise FieldGroupValidationError("联系人不属于该客户")
    if payload.opportunity_id is not None:
        opportunity = await get_scoped_opportunity(
            db, payload.opportunity_id, principal
        )
        if opportunity.customer_id != customer.id:
            raise FieldGroupValidationError("商机不属于该客户")

    visit = Visit(
        customer_id=customer.id,
        primary_contact_id=payload.primary_contact_id,
        opportunity_id=payload.opportunity_id,
        purpose=payload.purpose.value if payload.purpose else None,
        method=payload.method.value if payload.method else None,
        owner_user_id=principal.user.id,
        team_id=principal.user.team_id,
        visit_at=payload.visit_at,
        raw_notes=payload.raw_notes,
        status=payload.status.value,
    )
    db.add(visit)
    await db.commit()
    return visit


@router.get("/{visit_id}", response_model=VisitOut)
async def get_visit(
    visit_id: uuid.UUID,
    principal: Principal = Depends(visit_read),
    db: AsyncSession = Depends(get_session),
) -> Visit:
    return await get_scoped_visit(db, visit_id, principal)


@router.patch("/{visit_id}", response_model=VisitOut)
async def update_visit(
    visit_id: uuid.UUID,
    payload: VisitUpdate,
    principal: Principal = Depends(visit_write),
    db: AsyncSession = Depends(get_session),
) -> Visit:
    visit = await get_scoped_visit(db, visit_id, principal)
    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value
    if "purpose" in updates and updates["purpose"] is not None:
        updates["purpose"] = updates["purpose"].value
    if "method" in updates and updates["method"] is not None:
        updates["method"] = updates["method"].value
    if "primary_contact_id" in updates and updates["primary_contact_id"] is not None:
        contact = await get_scoped_contact(
            db, updates["primary_contact_id"], principal
        )
        if contact.customer_id != visit.customer_id:
            raise FieldGroupValidationError("联系人不属于该客户")
    if "opportunity_id" in updates and updates["opportunity_id"] is not None:
        opportunity = await get_scoped_opportunity(
            db, updates["opportunity_id"], principal
        )
        if opportunity.customer_id != visit.customer_id:
            raise FieldGroupValidationError("商机不属于该客户")

    for key, value in updates.items():
        setattr(visit, key, value)
    await db.commit()
    return visit


@router.delete("/{visit_id}", status_code=204)
async def delete_visit(
    visit_id: uuid.UUID,
    principal: Principal = Depends(visit_write),
    db: AsyncSession = Depends(get_session),
) -> Response:
    visit = await get_scoped_visit(db, visit_id, principal)
    visit.deleted_at = datetime.now(UTC)
    visit.deleted_by = principal.user.id
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="visit.delete",
        entity_type="visit",
        entity_id=visit.id,
        before_snapshot={
            "customer_id": str(visit.customer_id),
            "visit_at": visit.visit_at.isoformat(),
            "status": visit.status,
        },
    )
    await db.commit()
    return Response(status_code=204)
