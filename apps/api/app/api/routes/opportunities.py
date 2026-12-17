"""Opportunity CRUD; writes go through OpportunityWriteService."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.domain.opportunity import OpportunityChanges, OpportunityStatus, StageCode
from app.models import FollowupTask, Opportunity, OpportunityStageEvent
from app.schemas.opportunity import (
    OpportunityCreate,
    OpportunityOut,
    OpportunityUpdate,
    OpportunityUpdateResult,
    StageEventOut,
)
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_customer, get_scoped_opportunity
from app.services.audit import write_audit
from app.services.opportunity_write import OpportunityWriteService
from app.services.pagination import paginate

router = APIRouter(prefix="/opportunities", tags=["opportunities"])
opportunity_read = require_permission(PermissionKey.OPPORTUNITY_READ)
opportunity_write = require_permission(PermissionKey.OPPORTUNITY_WRITE, csrf=True)


@router.get("", response_model=list[OpportunityOut])
async def list_opportunities(
    response: Response,
    customer_id: uuid.UUID | None = Query(None),
    stage_code: StageCode | None = Query(None),
    status: OpportunityStatus | None = Query(None),
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(opportunity_read),
    db: AsyncSession = Depends(get_session),
) -> list[Opportunity]:
    stmt = (
        select(Opportunity)
        .where(Opportunity.deleted_at.is_(None))
        .order_by(Opportunity.created_at.desc(), Opportunity.id)
    )
    predicate = build_scope_filter(
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    if customer_id is not None:
        stmt = stmt.where(Opportunity.customer_id == customer_id)
    if stage_code is not None:
        stmt = stmt.where(Opportunity.stage_code == stage_code.value)
    if status is not None:
        stmt = stmt.where(Opportunity.status == status.value)
    if q:
        stmt = stmt.where(Opportunity.name.ilike(f"%{q}%"))
    return await paginate(
        db, stmt, limit=limit, offset=offset, response=response
    )


@router.post("", response_model=OpportunityOut, status_code=201)
async def create_opportunity(
    payload: OpportunityCreate,
    principal: Principal = Depends(opportunity_write),
    db: AsyncSession = Depends(get_session),
) -> Opportunity:
    customer = await get_scoped_customer(db, payload.customer_id, principal)
    opportunity = Opportunity(
        customer_id=customer.id,
        name=payload.name,
        owner_user_id=principal.user.id,
        team_id=principal.user.team_id,
        stage_code=StageCode.INITIAL_CONTACT.value,
        status=OpportunityStatus.OPEN.value,
        amount_mode="unknown",
        expected_close_precision="unknown",
        version=1,
    )
    db.add(opportunity)
    await db.flush()
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="opportunity.create",
        entity_type="opportunity",
        entity_id=opportunity.id,
        after_snapshot={
            "customer_id": str(customer.id),
            "name": opportunity.name,
            "stage_code": opportunity.stage_code,
        },
    )
    await db.commit()
    return opportunity


@router.get("/{opportunity_id}", response_model=OpportunityOut)
async def get_opportunity(
    opportunity_id: uuid.UUID,
    principal: Principal = Depends(opportunity_read),
    db: AsyncSession = Depends(get_session),
) -> Opportunity:
    return await get_scoped_opportunity(db, opportunity_id, principal)


@router.patch("/{opportunity_id}", response_model=OpportunityUpdateResult)
async def update_opportunity(
    opportunity_id: uuid.UUID,
    payload: OpportunityUpdate,
    principal: Principal = Depends(opportunity_write),
    db: AsyncSession = Depends(get_session),
) -> OpportunityUpdateResult:
    changes = OpportunityChanges(
        name=payload.name,
        status=payload.status,
        stage_code=payload.stage_code,
        amount_group=payload.amount_group,
        expected_close_group=payload.expected_close_group,
    )
    result = await OpportunityWriteService(db).apply(
        opportunity_id=opportunity_id,
        base_version=payload.base_version,
        changes=changes,
        principal=principal,
    )
    await db.commit()
    return OpportunityUpdateResult(
        opportunity=OpportunityOut.model_validate(result.opportunity),
        changed_groups=result.changed_groups,
    )


@router.get("/{opportunity_id}/stage-events", response_model=list[StageEventOut])
async def list_stage_events(
    opportunity_id: uuid.UUID,
    principal: Principal = Depends(opportunity_read),
    db: AsyncSession = Depends(get_session),
) -> list[OpportunityStageEvent]:
    await get_scoped_opportunity(db, opportunity_id, principal)
    stmt = (
        select(OpportunityStageEvent)
        .where(OpportunityStageEvent.opportunity_id == opportunity_id)
        .order_by(OpportunityStageEvent.changed_at.asc(), OpportunityStageEvent.id)
    )
    return list((await db.execute(stmt)).scalars().all())


@router.delete("/{opportunity_id}", status_code=204)
async def delete_opportunity(
    opportunity_id: uuid.UUID,
    principal: Principal = Depends(opportunity_write),
    db: AsyncSession = Depends(get_session),
) -> Response:
    opportunity = await get_scoped_opportunity(db, opportunity_id, principal)
    now = datetime.now(UTC)
    opportunity.deleted_at = now
    opportunity.deleted_by = principal.user.id
    await db.execute(
        update(FollowupTask)
        .where(
            FollowupTask.opportunity_id == opportunity.id,
            FollowupTask.status == "open",
        )
        .values(status="cancelled")
    )
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="opportunity.delete",
        entity_type="opportunity",
        entity_id=opportunity.id,
        before_snapshot={
            "name": opportunity.name,
            "customer_id": str(opportunity.customer_id),
            "stage_code": opportunity.stage_code,
            "status": opportunity.status,
        },
    )
    await db.commit()
    return Response(status_code=204)
