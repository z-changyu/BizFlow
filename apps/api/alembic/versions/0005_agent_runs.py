"""P3: agent runs, events and extraction evidence.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")
NEW_UUID = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "visit_id",
            UUID,
            sa.ForeignKey("visits.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_by_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("scope_snapshot", postgresql.JSONB, nullable=False),
        sa.Column("scope_policy_version", sa.String(20), nullable=False, server_default="v1"),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column(
            "review_status", sa.String(20), nullable=False, server_default="pending"
        ),
        sa.Column("input_snapshot", postgresql.JSONB),
        sa.Column("output_snapshot", postgresql.JSONB),
        sa.Column("diff_snapshot", postgresql.JSONB),
        sa.Column("provider", sa.String(40)),
        sa.Column("model", sa.String(120)),
        sa.Column("prompt_version", sa.String(20)),
        sa.Column("schema_version", sa.String(20)),
        sa.Column("workflow_version", sa.String(20)),
        sa.Column("confidence_policy_version", sa.String(20)),
        sa.Column("fixture_id", sa.String(80)),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "status IN ('queued','running','completed','failed')",
            name="ck_agent_runs_status",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending','approved','approved_with_edits','rejected','deferred')",
            name="ck_agent_runs_review_status",
        ),
    )
    op.create_index("ix_agent_runs_visit", "agent_runs", ["visit_id", "created_at"])
    op.create_index("ix_agent_runs_status", "agent_runs", ["status"])

    op.create_table(
        "agent_events",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "agent_run_id",
            UUID,
            sa.ForeignKey("agent_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_seq", sa.Integer, nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column("payload", postgresql.JSONB),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.UniqueConstraint("agent_run_id", "event_seq", name="uq_agent_events_run_seq"),
    )

    op.create_table(
        "extraction_evidences",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "agent_run_id",
            UUID,
            sa.ForeignKey("agent_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("field_name", sa.String(80), nullable=False),
        sa.Column(
            "source_attachment_id",
            UUID,
            sa.ForeignKey("attachments.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "attachment_page_id",
            UUID,
            sa.ForeignKey("attachment_pages.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "attachment_block_id",
            UUID,
            sa.ForeignKey("attachment_blocks.id", ondelete="SET NULL"),
        ),
        sa.Column("source_text", sa.Text),
        sa.Column("locator_type", sa.String(20), nullable=False),
        sa.Column("locator_json", postgresql.JSONB, nullable=False),
        sa.Column("confidence_score", sa.Numeric(4, 3)),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "locator_type IN ('page','paragraph','table_cell','char_range','image_bbox')",
            name="ck_extraction_evidences_locator",
        ),
    )
    op.create_index(
        "ix_extraction_evidences_run",
        "extraction_evidences",
        ["agent_run_id", "field_name"],
    )


def downgrade() -> None:
    op.drop_index("ix_extraction_evidences_run", table_name="extraction_evidences")
    op.drop_table("extraction_evidences")
    op.drop_table("agent_events")
    op.drop_index("ix_agent_runs_status", table_name="agent_runs")
    op.drop_index("ix_agent_runs_visit", table_name="agent_runs")
    op.drop_table("agent_runs")
