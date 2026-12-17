"""Follow-up task CRUD, scoped by assignee and team."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.db.session import get_session
from app.domain.enums import TaskStatus
from app.domain.errors import FieldGroupValidationError
from app.models import FollowupTask, RolePermission, User
from app.schemas.task import TaskCreate, TaskOut, TaskUpdate
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import (
    get_scoped_opportunity,
    get_scoped_task,
    get_scoped_user,
    get_scoped_visit,
)
from app.services.audit import write_audit
from app.services.pagination import paginate

router = APIRouter(prefix="/tasks", tags=["tasks"])
task_read = require_permission(PermissionKey.TASK_READ)
task_write = require_permission(PermissionKey.TASK_WRITE, csrf=True)


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    response: Response,
    status: TaskStatus | None = Query(None),
    assignee_id: uuid.UUID | None = Query(None),
    opportunity_id: uuid.UUID | None = Query(None),
    overdue: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(task_read),
    db: AsyncSession = Depends(get_session),
) -> list[FollowupTask]:
    stmt = (
        select(FollowupTask)
        .join(User, User.id == FollowupTask.assignee_id)
        .order_by(
            FollowupTask.due_at.asc().nulls_last(),
            FollowupTask.created_at.desc(),
        )
    )
    predicate = build_scope_filter(
        owner_column=FollowupTask.assignee_id,
        team_column=User.team_id,
        principal=principal,
    )
    if predicate is not None:
        stmt = stmt.where(predicate)
    if status is not None:
        stmt = stmt.where(FollowupTask.status == status.value)
    if assignee_id is not None:
        stmt = stmt.where(FollowupTask.assignee_id == assignee_id)
    if opportunity_id is not None:
        stmt = stmt.where(FollowupTask.opportunity_id == opportunity_id)
    if overdue:
        stmt = stmt.where(
            FollowupTask.due_at < func.now(),
            FollowupTask.status == TaskStatus.OPEN.value,
        )
    return await paginate(
        db, stmt, limit=limit, offset=offset, response=response
    )


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(
    payload: TaskCreate,
    principal: Principal = Depends(task_write),
    db: AsyncSession = Depends(get_session),
) -> FollowupTask:
    assignee_id = payload.assignee_id or principal.user.id
    if assignee_id != principal.user.id:
        assignment = await db.get(
            RolePermission,
            (principal.user.role_id, PermissionKey.TASK_ASSIGN.value),
        )
        if assignment is None:
            raise HTTPException(status_code=403, detail="没有分配任务的权限")
        assign_principal = Principal(user=principal.user, scope_type=assignment.scope_type)
        await get_scoped_user(db, assignee_id, assign_principal)

    opportunity = None
    visit = None
    if payload.opportunity_id is not None:
        opportunity = await get_scoped_opportunity(
            db, payload.opportunity_id, principal
        )
    if payload.visit_id is not None:
        visit = await get_scoped_visit(db, payload.visit_id, principal)
    if (
        opportunity is not None
        and visit is not None
        and opportunity.customer_id != visit.customer_id
    ):
        raise FieldGroupValidationError("商机和拜访不属于同一客户")

    task = FollowupTask(
        title=payload.title,
        assignee_id=assignee_id,
        created_by=principal.user.id,
        opportunity_id=payload.opportunity_id,
        visit_id=payload.visit_id,
        due_at=payload.due_at,
        status=TaskStatus.OPEN.value,
        priority=payload.priority.value,
    )
    db.add(task)
    await db.commit()
    return task


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: uuid.UUID,
    principal: Principal = Depends(task_read),
    db: AsyncSession = Depends(get_session),
) -> FollowupTask:
    return await get_scoped_task(db, task_id, principal)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    principal: Principal = Depends(task_write),
    db: AsyncSession = Depends(get_session),
) -> FollowupTask:
    task = await get_scoped_task(db, task_id, principal)
    updates = payload.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value
    if "priority" in updates and updates["priority"] is not None:
        updates["priority"] = updates["priority"].value

    for key, value in updates.items():
        setattr(task, key, value)
    await db.commit()
    return task


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: uuid.UUID,
    principal: Principal = Depends(task_write),
    db: AsyncSession = Depends(get_session),
) -> Response:
    task = await get_scoped_task(db, task_id, principal)
    before_status = task.status
    task.status = "cancelled"
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="task.cancel",
        entity_type="followup_task",
        entity_id=task.id,
        before_snapshot={
            "title": task.title,
            "status": before_status,
            "assignee_id": str(task.assignee_id) if task.assignee_id else None,
        },
    )
    await db.commit()
    return Response(status_code=204)
