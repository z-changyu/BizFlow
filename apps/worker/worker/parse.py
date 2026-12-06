"""ARQ job: parse one attachment and persist pages/blocks/report."""

import resource
import uuid

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.attachments import parse_attachment_record


def _limit_memory() -> None:
    limit_mb = settings.parse_max_memory_mb
    if limit_mb <= 0:
        return
    limit_bytes = limit_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))


async def parse_attachment(ctx, attachment_id: str) -> dict:
    _limit_memory()
    async with SessionLocal() as db:
        attachment = await parse_attachment_record(db, uuid.UUID(attachment_id))
        if attachment is None:
            return {"attachment_id": attachment_id, "status": "missing"}
        return {"attachment_id": attachment_id, "status": attachment.parse_status}
