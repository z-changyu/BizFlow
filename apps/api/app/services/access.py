"""Scoped loaders used by routes to avoid leaking out-of-range records."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.errors import EntityNotFoundError
from app.models import (
    Attachment,
    Contact,
    Customer,
    FollowupTask,
    Opportunity,
    User,
    Visit,
)
from app.security.principal import Principal
from app.security.scope import build_scope_filter


def _apply_scope(stmt, *, owner_column, team_column, principal: Principal):
    predicate = build_scope_filter(
        owner_column=owner_column,
        team_column=team_column,
        principal=principal,
    )
    return stmt.where(predicate) if predicate is not None else stmt


async def get_scoped_customer(
    db: AsyncSession, customer_id: uuid.UUID, principal: Principal
) -> Customer:
    stmt = select(Customer).where(
        Customer.id == customer_id,
        Customer.deleted_at.is_(None),
    )
    stmt = _apply_scope(
        stmt,
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    customer = (await db.execute(stmt)).scalar_one_or_none()
    if customer is None:
        raise EntityNotFoundError("客户不存在或不在当前数据范围内")
    return customer


async def get_scoped_contact(
    db: AsyncSession, contact_id: uuid.UUID, principal: Principal
) -> Contact:
    stmt = (
        select(Contact)
        .join(Customer, Customer.id == Contact.customer_id)
        .where(
            Contact.id == contact_id,
            Contact.deleted_at.is_(None),
            Customer.deleted_at.is_(None),
        )
    )
    stmt = _apply_scope(
        stmt,
        owner_column=Customer.owner_user_id,
        team_column=Customer.team_id,
        principal=principal,
    )
    contact = (await db.execute(stmt)).scalar_one_or_none()
    if contact is None:
        raise EntityNotFoundError("联系人不存在或不在当前数据范围内")
    return contact


async def get_scoped_visit(
    db: AsyncSession, visit_id: uuid.UUID, principal: Principal
) -> Visit:
    stmt = select(Visit).where(Visit.id == visit_id, Visit.deleted_at.is_(None))
    stmt = _apply_scope(
        stmt,
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    visit = (await db.execute(stmt)).scalar_one_or_none()
    if visit is None:
        raise EntityNotFoundError("拜访不存在或不在当前数据范围内")
    return visit


async def get_scoped_opportunity(
    db: AsyncSession, opportunity_id: uuid.UUID, principal: Principal
) -> Opportunity:
    stmt = select(Opportunity).where(
        Opportunity.id == opportunity_id,
        Opportunity.deleted_at.is_(None),
    )
    stmt = _apply_scope(
        stmt,
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    opportunity = (await db.execute(stmt)).scalar_one_or_none()
    if opportunity is None:
        raise EntityNotFoundError("商机不存在或不在当前数据范围内")
    return opportunity


async def get_scoped_task(
    db: AsyncSession, task_id: uuid.UUID, principal: Principal
) -> FollowupTask:
    stmt = (
        select(FollowupTask)
        .join(User, User.id == FollowupTask.assignee_id)
        .where(FollowupTask.id == task_id)
    )
    stmt = _apply_scope(
        stmt,
        owner_column=FollowupTask.assignee_id,
        team_column=User.team_id,
        principal=principal,
    )
    task = (await db.execute(stmt)).scalar_one_or_none()
    if task is None:
        raise EntityNotFoundError("任务不存在或不在当前数据范围内")
    return task


async def get_scoped_user(
    db: AsyncSession, user_id: uuid.UUID, principal: Principal
) -> User:
    stmt = select(User).where(User.id == user_id, User.status == "active")
    stmt = _apply_scope(
        stmt,
        owner_column=User.id,
        team_column=User.team_id,
        principal=principal,
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise EntityNotFoundError("用户不存在或不在当前数据范围内")
    return user


async def get_scoped_attachment(
    db: AsyncSession, attachment_id: uuid.UUID, principal: Principal
) -> Attachment:
    stmt = (
        select(Attachment)
        .join(Visit, Visit.id == Attachment.visit_id)
        .where(Attachment.id == attachment_id, Visit.deleted_at.is_(None))
    )
    stmt = _apply_scope(
        stmt,
        owner_column=Visit.owner_user_id,
        team_column=Visit.team_id,
        principal=principal,
    )
    attachment = (await db.execute(stmt)).scalar_one_or_none()
    if attachment is None:
        raise EntityNotFoundError("附件不存在或不在当前数据范围内")
    return attachment
