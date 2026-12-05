"""ARQ job: parse one attachment and persist pages/blocks/report."""

import uuid

from app.db.session import SessionLocal
from app.services.attachments import parse_attachment_record


async def parse_attachment(ctx, attachment_id: str) -> dict:
    async with SessionLocal() as db:
        attachment = await parse_attachment_record(db, uuid.UUID(attachment_id))
        if attachment is None:
            return {"attachment_id": attachment_id, "status": "missing"}
        return {"attachment_id": attachment_id, "status": attachment.parse_status}
