"""Attachment upload, listing, detail, parse report and reparse."""

import asyncio
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.config import settings
from app.db.session import get_session
from app.domain.errors import FieldGroupValidationError
from app.models import Attachment, AttachmentBlock, AttachmentPage
from app.schemas.attachment import AttachmentOut, AttachmentReportOut
from app.security.principal import Principal
from app.security.rbac import PermissionKey
from app.services.access import get_scoped_attachment, get_scoped_visit
from app.services.attachments import create_attachment, enqueue_parse
from app.services.audit import write_audit
from app.services.storage import read_bytes

router = APIRouter(tags=["attachments"])
visit_read = require_permission(PermissionKey.VISIT_READ)
visit_write = require_permission(PermissionKey.VISIT_WRITE, csrf=True)


def attachment_out(attachment: Attachment) -> AttachmentOut:
    return AttachmentOut(
        id=attachment.id,
        visit_id=attachment.visit_id,
        filename=attachment.filename,
        mime_type=attachment.mime_type,
        file_size=attachment.file_size,
        parse_status=attachment.parse_status,
        parser_type=attachment.parser_type,
        parse_report=attachment.parse_report_json,
        created_at=attachment.created_at,
    )


@router.post(
    "/visits/{visit_id}/attachments",
    response_model=AttachmentOut,
    status_code=201,
)
async def upload_attachment(
    visit_id: uuid.UUID,
    file: UploadFile = File(...),
    principal: Principal = Depends(visit_write),
    db: AsyncSession = Depends(get_session),
) -> AttachmentOut:
    visit = await get_scoped_visit(db, visit_id, principal)
    data = await file.read(settings.upload_max_bytes + 1)
    if len(data) > settings.upload_max_bytes:
        raise FieldGroupValidationError(
            f"文件超过 {settings.upload_max_bytes} 字节限制"
        )
    attachment = await create_attachment(
        db,
        visit=visit,
        filename=file.filename or "",
        content_type=file.content_type,
        data=data,
    )
    await db.commit()
    await db.refresh(attachment)
    await enqueue_parse(attachment.id)
    return attachment_out(attachment)


@router.get("/visits/{visit_id}/attachments", response_model=list[AttachmentOut])
async def list_attachments(
    visit_id: uuid.UUID,
    principal: Principal = Depends(visit_read),
    db: AsyncSession = Depends(get_session),
) -> list[AttachmentOut]:
    visit = await get_scoped_visit(db, visit_id, principal)
    stmt = (
        select(Attachment)
        .where(Attachment.visit_id == visit.id)
        .order_by(Attachment.created_at.desc(), Attachment.id)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [attachment_out(item) for item in rows]


@router.get("/attachments/{attachment_id}", response_model=AttachmentOut)
async def get_attachment(
    attachment_id: uuid.UUID,
    principal: Principal = Depends(visit_read),
    db: AsyncSession = Depends(get_session),
) -> AttachmentOut:
    attachment = await get_scoped_attachment(db, attachment_id, principal)
    return attachment_out(attachment)


@router.get("/attachments/{attachment_id}/download")
async def download_attachment(
    attachment_id: uuid.UUID,
    principal: Principal = Depends(visit_read),
    db: AsyncSession = Depends(get_session),
) -> Response:
    attachment = await get_scoped_attachment(db, attachment_id, principal)
    data = await asyncio.to_thread(read_bytes, attachment.object_key)
    await write_audit(
        db,
        actor_user_id=principal.user.id,
        action="attachment.download",
        entity_type="attachment",
        entity_id=attachment.id,
        after_snapshot={
            "filename": attachment.filename,
            "file_size": attachment.file_size,
        },
    )
    await db.commit()
    filename = quote(attachment.filename)
    return Response(
        content=data,
        media_type=attachment.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{filename}"
            )
        },
    )


@router.get(
    "/attachments/{attachment_id}/parse-report",
    response_model=AttachmentReportOut,
)
async def get_parse_report(
    attachment_id: uuid.UUID,
    principal: Principal = Depends(visit_read),
    db: AsyncSession = Depends(get_session),
) -> AttachmentReportOut:
    attachment = await get_scoped_attachment(db, attachment_id, principal)
    page_count = await db.scalar(
        select(func.count())
        .select_from(AttachmentPage)
        .where(AttachmentPage.attachment_id == attachment.id)
    )
    block_count = await db.scalar(
        select(func.count())
        .select_from(AttachmentBlock)
        .where(AttachmentBlock.attachment_id == attachment.id)
    )
    return AttachmentReportOut(
        attachment_id=attachment.id,
        filename=attachment.filename,
        parse_status=attachment.parse_status,
        parser_type=attachment.parser_type,
        report=attachment.parse_report_json,
        page_count=page_count or 0,
        block_count=block_count or 0,
    )


@router.post(
    "/attachments/{attachment_id}/reparse",
    response_model=AttachmentOut,
)
async def reparse_attachment(
    attachment_id: uuid.UUID,
    principal: Principal = Depends(visit_write),
    db: AsyncSession = Depends(get_session),
) -> AttachmentOut:
    attachment = await get_scoped_attachment(db, attachment_id, principal)
    attachment.parse_status = "pending"
    attachment.parser_type = None
    attachment.parse_report_json = None
    await db.commit()
    await db.refresh(attachment)
    await enqueue_parse(attachment.id)
    return attachment_out(attachment)
