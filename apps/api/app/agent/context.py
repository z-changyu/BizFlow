"""Load visit context for an AgentRun under the current user's scope."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.errors import AgentPermissionError
from app.core.config import settings
from app.models import (
    Attachment,
    AttachmentBlock,
    AttachmentPage,
    Contact,
    Customer,
    Opportunity,
    Role,
    RolePermission,
    User,
)
from app.security.principal import CurrentUser, Principal
from app.security.rbac import PermissionKey
from app.security.scope import build_scope_filter
from app.services.access import get_scoped_customer, get_scoped_visit


async def load_principal(db: AsyncSession, run) -> Principal:
    if run.created_by_user_id is None:
        raise AgentPermissionError("AgentRun 缺少发起人")
    user = await db.get(User, run.created_by_user_id)
    if user is None or user.status != "active":
        raise AgentPermissionError("发起人不存在或已被禁用")
    role = await db.get(Role, user.role_id)
    if role is None:
        raise AgentPermissionError("发起人角色不存在")
    permission = await db.get(
        RolePermission, (user.role_id, PermissionKey.VISIT_READ.value)
    )
    if permission is None:
        raise AgentPermissionError("发起人没有拜访读取权限")
    # The run also reads opportunities and contacts; without these the caller
    # must not start an analysis at all.
    for key in (
        PermissionKey.OPPORTUNITY_READ,
        PermissionKey.CONTACT_READ,
        PermissionKey.CUSTOMER_READ,
    ):
        if await db.get(RolePermission, (user.role_id, key.value)) is None:
            raise AgentPermissionError(f"发起人没有 {key.value} 权限")

    current = CurrentUser(
        id=user.id,
        email=user.email,
        name=user.name,
        role_id=role.id,
        role_code=role.role_code,
        team_id=user.team_id,
        session_id=uuid.uuid4(),
        session_token="agent",
    )
    return Principal(user=current, scope_type=permission.scope_type)


def _customer_dict(customer: Customer) -> dict[str, Any]:
    return {
        "id": str(customer.id),
        "name": customer.name,
        "industry": customer.industry,
        "region": customer.region,
    }


def _contact_dict(contact: Contact) -> dict[str, Any]:
    return {
        "id": str(contact.id),
        "name": contact.name,
        "title": contact.title,
        "decision_role": contact.decision_role,
    }


def _opportunity_dict(opportunity: Opportunity) -> dict[str, Any]:
    return {
        "id": str(opportunity.id),
        "name": opportunity.name,
        "stage_code": opportunity.stage_code,
        "status": opportunity.status,
        "amount_mode": opportunity.amount_mode,
        "amount_value": (
            str(opportunity.amount_value)
            if opportunity.amount_value is not None
            else None
        ),
        "amount_min_value": (
            str(opportunity.amount_min_value)
            if opportunity.amount_min_value is not None
            else None
        ),
        "amount_max_value": (
            str(opportunity.amount_max_value)
            if opportunity.amount_max_value is not None
            else None
        ),
        "amount_currency": opportunity.amount_currency,
        "amount_is_estimate": opportunity.amount_is_estimate,
        "expected_close_start": (
            opportunity.expected_close_start.isoformat()
            if opportunity.expected_close_start
            else None
        ),
        "expected_close_end": (
            opportunity.expected_close_end.isoformat()
            if opportunity.expected_close_end
            else None
        ),
        "expected_close_precision": opportunity.expected_close_precision,
        "version": opportunity.version,
    }


async def load_context(db: AsyncSession, run, principal: Principal) -> dict[str, Any]:
    visit = await get_scoped_visit(db, run.visit_id, principal)
    customer = await get_scoped_customer(db, visit.customer_id, principal)

    contacts = (
        await db.execute(
            select(Contact)
            .where(
                Contact.customer_id == customer.id,
                Contact.deleted_at.is_(None),
            )
            .order_by(Contact.created_at)
        )
    ).scalars().all()

    opportunity_stmt = (
        select(Opportunity)
        .where(
            Opportunity.customer_id == customer.id,
            Opportunity.deleted_at.is_(None),
        )
        .order_by(Opportunity.created_at.desc())
        .limit(20)
    )
    predicate = build_scope_filter(
        owner_column=Opportunity.owner_user_id,
        team_column=Opportunity.team_id,
        principal=principal,
    )
    if predicate is not None:
        opportunity_stmt = opportunity_stmt.where(predicate)
    opportunities = (await db.execute(opportunity_stmt)).scalars().all()

    attachments = (
        await db.execute(
            select(Attachment)
            .where(
                Attachment.visit_id == visit.id,
                Attachment.parse_status.in_(("succeeded", "partial")),
            )
            .order_by(Attachment.created_at)
        )
    ).scalars().all()

    pages: list[AttachmentPage] = []
    blocks: list[AttachmentBlock] = []
    attachment_ids = [item.id for item in attachments]
    if attachment_ids:
        pages = list(
            (
                await db.execute(
                    select(AttachmentPage)
                    .where(AttachmentPage.attachment_id.in_(attachment_ids))
                    .order_by(AttachmentPage.attachment_id, AttachmentPage.page_no)
                )
            ).scalars().all()
        )
        blocks = list(
            (
                await db.execute(
                    select(AttachmentBlock)
                    .where(AttachmentBlock.attachment_id.in_(attachment_ids))
                    .order_by(AttachmentBlock.attachment_id, AttachmentBlock.block_no)
                )
            ).scalars().all()
        )

    pages_by_attachment: dict[uuid.UUID, list[AttachmentPage]] = {}
    for page in pages:
        pages_by_attachment.setdefault(page.attachment_id, []).append(page)
    blocks_by_attachment: dict[uuid.UUID, list[AttachmentBlock]] = {}
    for block in blocks:
        blocks_by_attachment.setdefault(block.attachment_id, []).append(block)

    # Build the context line by line so a truncated tail is never left
    # citable: a locator the model cannot see must not be accepted as evidence.
    max_chars = settings.agent_max_context_chars
    lines: list[str] = []
    used_chars = 0
    truncated = False
    excluded_locators: list[dict[str, Any]] = []
    kept_page_ids: set[uuid.UUID] = set()
    kept_block_ids: set[uuid.UUID] = set()

    def _append(line: str) -> bool:
        nonlocal used_chars, truncated
        if truncated:
            return False
        cost = len(line) + (1 if lines else 0)
        if used_chars + cost > max_chars:
            truncated = True
            return False
        lines.append(line)
        used_chars += cost
        return True

    if visit.raw_notes:
        _append("拜访纪要：\n" + visit.raw_notes)
    for attachment in attachments:
        if not _append(
            f"\n附件 {attachment.filename} (attachment_id={attachment.id})"
        ):
            excluded_locators.append(
                {
                    "attachment_id": str(attachment.id),
                    "locator_type": "attachment",
                    "locator": {},
                    "reason": "context_truncated",
                }
            )
            continue
        for page in pages_by_attachment.get(attachment.id, []):
            if _append(
                f"[attachment:{attachment.id} page:{page.page_no}] {page.text}"
            ):
                kept_page_ids.add(page.id)
            else:
                excluded_locators.append(
                    {
                        "attachment_id": str(attachment.id),
                        "locator_type": "page",
                        "locator": {"page_no": page.page_no},
                        "reason": "context_truncated",
                    }
                )
        for block in blocks_by_attachment.get(attachment.id, []):
            if block.block_type == "paragraph":
                locator = f"paragraph:{block.paragraph_index}"
            else:
                locator = (
                    f"table:{block.table_index} row:{block.row_index} "
                    f"column:{block.column_index}"
                )
            if _append(f"[attachment:{attachment.id} {locator}] {block.text}"):
                kept_block_ids.add(block.id)
            else:
                excluded_locators.append(
                    {
                        "attachment_id": str(attachment.id),
                        "locator_type": (
                            "paragraph"
                            if block.block_type == "paragraph"
                            else "table_cell"
                        ),
                        "locator": {
                            "paragraph_index": block.paragraph_index,
                            "table_index": block.table_index,
                            "row_index": block.row_index,
                            "column_index": block.column_index,
                        },
                        "reason": "context_truncated",
                    }
                )

    context_text = "\n".join(lines).strip()

    if truncated:
        pages = [page for page in pages if page.id in kept_page_ids]
        blocks = [block for block in blocks if block.id in kept_block_ids]

    primary_contact = next(
        (item for item in contacts if item.id == visit.primary_contact_id), None
    )

    return {
        "visit_id": str(visit.id),
        "visit_notes": visit.raw_notes or "",
        "visit": {
            "id": str(visit.id),
            "visit_at": visit.visit_at.isoformat(),
            "status": visit.status,
            "primary_contact_id": (
                str(visit.primary_contact_id) if visit.primary_contact_id else None
            ),
            "primary_contact_name": primary_contact.name if primary_contact else None,
        },
        "customer": _customer_dict(customer),
        "contacts": [_contact_dict(item) for item in contacts],
        "opportunities": [_opportunity_dict(item) for item in opportunities],
        "attachments": [
            {
                "id": str(item.id),
                "filename": item.filename,
                "mime_type": item.mime_type,
                "parse_status": item.parse_status,
                "parser_type": item.parser_type,
            }
            for item in attachments
        ],
        "pages": [
            {
                "id": str(page.id),
                "attachment_id": str(page.attachment_id),
                "page_no": page.page_no,
                "text": page.text,
                "ocr_used": page.ocr_used,
            }
            for page in pages
        ],
        "blocks": [
            {
                "id": str(block.id),
                "attachment_id": str(block.attachment_id),
                "block_no": block.block_no,
                "block_type": block.block_type,
                "paragraph_index": block.paragraph_index,
                "table_index": block.table_index,
                "row_index": block.row_index,
                "column_index": block.column_index,
                "text": block.text,
            }
            for block in blocks
        ],
        "context_text": context_text,
        "context_truncated": truncated,
        "excluded_locators": excluded_locators,
    }
