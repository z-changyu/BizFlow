"""P2: attachments, page text and DOCX blocks.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")
NEW_UUID = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "attachments",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "visit_id",
            UUID,
            sa.ForeignKey("visits.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("file_size", sa.BigInteger, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "parse_status", sa.String(20), nullable=False, server_default="pending"
        ),
        sa.Column("parser_type", sa.String(40)),
        sa.Column("parse_report_json", postgresql.JSONB),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "parse_status IN ('pending','processing','succeeded','partial','failed')",
            name="ck_attachments_parse_status",
        ),
    )
    op.create_index("ix_attachments_visit", "attachments", ["visit_id"])

    op.create_table(
        "attachment_pages",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "attachment_id",
            UUID,
            sa.ForeignKey("attachments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_no", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False, server_default=""),
        sa.Column("char_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("ocr_used", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column(
            "parse_status", sa.String(20), nullable=False, server_default="succeeded"
        ),
        sa.CheckConstraint(
            "parse_status IN ('succeeded','partial','failed')",
            name="ck_attachment_pages_status",
        ),
        sa.UniqueConstraint(
            "attachment_id", "page_no", name="uq_attachment_pages_attachment_page"
        ),
    )
    op.create_index(
        "ix_attachment_pages_attachment", "attachment_pages", ["attachment_id"]
    )

    op.create_table(
        "attachment_blocks",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "attachment_id",
            UUID,
            sa.ForeignKey("attachments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("block_no", sa.Integer, nullable=False),
        sa.Column("block_type", sa.String(20), nullable=False),
        sa.Column("paragraph_index", sa.Integer),
        sa.Column("table_index", sa.Integer),
        sa.Column("row_index", sa.Integer),
        sa.Column("column_index", sa.Integer),
        sa.Column("text", sa.Text, nullable=False),
        sa.CheckConstraint(
            "block_type IN ('paragraph','table_cell')",
            name="ck_attachment_blocks_type",
        ),
        sa.UniqueConstraint(
            "attachment_id", "block_no", name="uq_attachment_blocks_attachment_block"
        ),
    )
    op.create_index(
        "ix_attachment_blocks_attachment", "attachment_blocks", ["attachment_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_attachment_blocks_attachment", table_name="attachment_blocks")
    op.drop_table("attachment_blocks")
    op.drop_index("ix_attachment_pages_attachment", table_name="attachment_pages")
    op.drop_table("attachment_pages")
    op.drop_index("ix_attachments_visit", table_name="attachments")
    op.drop_table("attachments")
