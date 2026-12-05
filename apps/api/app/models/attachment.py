"""Attachment, page and block tables for P2 parsing."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

PARSE_STATUSES = ("pending", "processing", "succeeded", "partial", "failed")
PAGE_STATUSES = ("succeeded", "partial", "failed")


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (
        sa.CheckConstraint(
            "parse_status IN ('pending','processing','succeeded','partial','failed')",
            name="ck_attachments_parse_status",
        ),
        sa.Index("ix_attachments_visit", "visit_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("visits.id", ondelete="CASCADE"), nullable=False
    )
    object_key: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    filename: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    file_size: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    parse_status: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="pending"
    )
    parser_type: Mapped[str | None] = mapped_column(sa.String(40))
    parse_report_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
        onupdate=sa.func.now(),
    )


class AttachmentPage(Base):
    __tablename__ = "attachment_pages"
    __table_args__ = (
        sa.CheckConstraint(
            "parse_status IN ('succeeded','partial','failed')",
            name="ck_attachment_pages_status",
        ),
        sa.UniqueConstraint(
            "attachment_id", "page_no", name="uq_attachment_pages_attachment_page"
        ),
        sa.Index("ix_attachment_pages_attachment", "attachment_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    attachment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("attachments.id", ondelete="CASCADE"),
        nullable=False,
    )
    page_no: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    text: Mapped[str] = mapped_column(sa.Text, nullable=False, server_default="")
    char_count: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default="0"
    )
    ocr_used: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("false")
    )
    parse_status: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="succeeded"
    )


class AttachmentBlock(Base):
    __tablename__ = "attachment_blocks"
    __table_args__ = (
        sa.CheckConstraint(
            "block_type IN ('paragraph','table_cell')",
            name="ck_attachment_blocks_type",
        ),
        sa.UniqueConstraint(
            "attachment_id", "block_no", name="uq_attachment_blocks_attachment_block"
        ),
        sa.Index("ix_attachment_blocks_attachment", "attachment_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    attachment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("attachments.id", ondelete="CASCADE"),
        nullable=False,
    )
    block_no: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    block_type: Mapped[str] = mapped_column(sa.String(20), nullable=False)
    paragraph_index: Mapped[int | None] = mapped_column(sa.Integer)
    table_index: Mapped[int | None] = mapped_column(sa.Integer)
    row_index: Mapped[int | None] = mapped_column(sa.Integer)
    column_index: Mapped[int | None] = mapped_column(sa.Integer)
    text: Mapped[str] = mapped_column(sa.Text, nullable=False)
