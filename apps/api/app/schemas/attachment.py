"""Attachment API contracts."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AttachmentOut(BaseModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    filename: str
    mime_type: str
    file_size: int
    parse_status: str
    parser_type: str | None
    parse_report: dict[str, Any] | None
    created_at: datetime


class AttachmentReportOut(BaseModel):
    attachment_id: uuid.UUID
    filename: str
    parse_status: str
    parser_type: str | None
    report: dict[str, Any] | None
    page_count: int
    block_count: int
