"""Contact CRUD, scoped through the owning customer."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import Contact, Customer
from app.schemas.contact import ContactCreate, ContactOut, ContactUpdate
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_contact, get_scoped_customer

router = APIRouter(prefix="/contacts", tags=["contacts"])
contact_read = require_permission(PermissionKey.CONTACT_READ)
contact_write = require_permission(PermissionKey.CONTACT_WRITE, csrf=True)


@router.get("", response_model=list[ContactOut])
async def list_contacts(
    customer_id: uuid.UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(contact_read),
    db: AsyncSession = Depends(get_session),
) -> list[Contact]:
    stmt = (
        select(Contact)
        .join(Customer, Customer.id == Contact.customer_id)
        .order_by(Contact.created_at.desc(), Contact.id)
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
    if customer_id is not None:
        stmt = stmt.where(Contact.customer_id == customer_id)
    return list((await db.execute(stmt)).scalars().all())


@router.post("", response_model=ContactOut, status_code=201)
async def create_contact(
    payload: ContactCreate,
    principal: Principal = Depends(contact_write),
    db: AsyncSession = Depends(get_session),
) -> Contact:
    await get_scoped_customer(db, payload.customer_id, principal)
    contact = Contact(
        customer_id=payload.customer_id,
        name=payload.name,
        title=payload.title,
        email=payload.email,
        phone=payload.phone,
        decision_role=payload.decision_role,
    )
    db.add(contact)
    await db.commit()
    return contact


@router.get("/{contact_id}", response_model=ContactOut)
async def get_contact(
    contact_id: uuid.UUID,
    principal: Principal = Depends(contact_read),
    db: AsyncSession = Depends(get_session),
) -> Contact:
    return await get_scoped_contact(db, contact_id, principal)


@router.patch("/{contact_id}", response_model=ContactOut)
async def update_contact(
    contact_id: uuid.UUID,
    payload: ContactUpdate,
    principal: Principal = Depends(contact_write),
    db: AsyncSession = Depends(get_session),
) -> Contact:
    contact = await get_scoped_contact(db, contact_id, principal)
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(contact, key, value)
    await db.commit()
    return contact
