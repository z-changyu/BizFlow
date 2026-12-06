"""Attachment upload, enqueue and parse-record orchestration."""

import asyncio
import hashlib
import uuid
from pathlib import Path

import sqlalchemy as sa
from arq import create_pool
from arq.connections import RedisSettings
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.errors import FieldGroupValidationError
from app.models import Attachment, AttachmentBlock, AttachmentPage, Visit
from app.parsers import SUPPORTED_EXTENSIONS, parse_file
from app.parsers.base import ParseOutput, build_report
from app.services.storage import (
    build_object_key,
    delete_object,
    materialized_object,
    save_bytes,
)


def _safe_filename(filename: str) -> str:
    name = Path(filename).name[:255]
    if not name:
        raise FieldGroupValidationError("缺少文件名")
    return name


def _validate_upload(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise FieldGroupValidationError(f"不支持的文件类型：{suffix or '未知'}")
    if not data:
        raise FieldGroupValidationError("文件内容为空")
    if len(data) > settings.upload_max_bytes:
        raise FieldGroupValidationError(
            f"文件超过 {settings.upload_max_bytes} 字节限制"
        )
    return suffix


async def create_attachment(
    db: AsyncSession,
    *,
    visit: Visit,
    filename: str,
    content_type: str | None,
    data: bytes,
) -> Attachment:
    safe_name = _safe_filename(filename)
    suffix = _validate_upload(safe_name, data)

    count = await db.scalar(
        select(func.count())
        .select_from(Attachment)
        .where(Attachment.visit_id == visit.id)
    )
    if (count or 0) >= settings.upload_max_files_per_visit:
        raise FieldGroupValidationError(
            f"每个拜访最多 {settings.upload_max_files_per_visit} 个附件"
        )

    attachment_id = uuid.uuid4()
    object_key = build_object_key(visit.id, attachment_id, suffix)
    await asyncio.to_thread(save_bytes, object_key, data)

    attachment = Attachment(
        id=attachment_id,
        visit_id=visit.id,
        object_key=object_key,
        filename=safe_name,
        mime_type=content_type or "application/octet-stream",
        file_size=len(data),
        content_hash=hashlib.sha256(data).hexdigest(),
        parse_status="pending",
    )
    db.add(attachment)
    try:
        await db.flush()
    except Exception:
        await asyncio.to_thread(delete_object, object_key)
        raise
    return attachment


async def enqueue_parse(attachment_id: uuid.UUID) -> bool:
    try:
        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await redis.enqueue_job(
                "parse_attachment",
                str(attachment_id),
                _queue_name=settings.arq_parse_queue,
            )
        finally:
            await redis.aclose()
        return True
    except Exception:  # noqa: BLE001
        return False


async def parse_attachment_record(
    db: AsyncSession, attachment_id: uuid.UUID
) -> Attachment | None:
    attachment = await db.get(Attachment, attachment_id)
    if attachment is None:
        return None

    attachment.parse_status = "processing"
    await db.commit()

    try:
        object_key = attachment.object_key
        filename = attachment.filename

        def _parse() -> ParseOutput:
            with materialized_object(object_key) as path:
                return parse_file(path, filename)

        output = await asyncio.to_thread(_parse)

        await db.execute(
            sa.delete(AttachmentPage).where(
                AttachmentPage.attachment_id == attachment.id
            )
        )
        await db.execute(
            sa.delete(AttachmentBlock).where(
                AttachmentBlock.attachment_id == attachment.id
            )
        )
        for page in output.pages:
            db.add(
                AttachmentPage(
                    attachment_id=attachment.id,
                    page_no=page.page_no,
                    text=page.text,
                    char_count=len(page.text),
                    ocr_used=page.ocr_used,
                    parse_status=page.parse_status,
                )
            )
        for block in output.blocks:
            db.add(
                AttachmentBlock(
                    attachment_id=attachment.id,
                    block_no=block.block_no,
                    block_type=block.block_type,
                    paragraph_index=block.paragraph_index,
                    table_index=block.table_index,
                    row_index=block.row_index,
                    column_index=block.column_index,
                    text=block.text,
                )
            )

        attachment.parse_status = output.status
        attachment.parser_type = output.parser_type
        attachment.parse_report_json = output.report
        await db.commit()
        await db.refresh(attachment)
        return attachment
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        attachment = await db.get(Attachment, attachment_id)
        if attachment is None:
            return None
        attachment.parse_status = "failed"
        attachment.parse_report_json = build_report(
            parser_type=attachment.parser_type or "unknown",
            parser_version="1",
            error_code="parser_error",
            error_message=str(exc),
        )
        await db.commit()
        await db.refresh(attachment)
        return attachment
