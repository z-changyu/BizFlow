"""Whitelist aggregate counts for HR and business operations."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.models import Customer, FollowupTask, Opportunity, User, Visit
from app.schemas.dashboard import DashboardOverview
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
dashboard_read = require_permission(PermissionKey.DASHBOARD_READ)


def _scoped(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


@router.get("/overview", response_model=DashboardOverview)
async def overview(
    principal: Principal = Depends(dashboard_read),
    db: AsyncSession = Depends(get_session),
) -> DashboardOverview:
    customer_stmt = _scoped(
        select(func.count()).select_from(Customer),
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    visit_stmt = _scoped(
        select(func.count()).select_from(Visit).where(Visit.deleted_at.is_(None)),
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    opportunity_stmt = _scoped(
        select(func.count()).select_from(Opportunity),
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    task_stmt = _scoped(
        select(func.count())
        .select_from(FollowupTask)
        .join(User, User.id == FollowupTask.assignee_id),
        owner_column=FollowupTask.assignee_id,
        team_column=User.team_id,
        principal=principal,
    )

    customer_count = await db.scalar(customer_stmt)
    visit_count = await db.scalar(visit_stmt)
    opportunity_count = await db.scalar(opportunity_stmt)
    open_task_count = await db.scalar(
        task_stmt.where(FollowupTask.status == "open")
    )
    overdue_task_count = await db.scalar(
        task_stmt.where(
            FollowupTask.status == "open",
            FollowupTask.due_at < func.now(),
        )
    )
    return DashboardOverview(
        customer_count=customer_count or 0,
        visit_count=visit_count or 0,
        opportunity_count=opportunity_count or 0,
        open_task_count=open_task_count or 0,
        overdue_task_count=overdue_task_count or 0,
    )
