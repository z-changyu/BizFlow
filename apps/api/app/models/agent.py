"""AgentRun, AgentEvent and ExtractionEvidence tables for P3."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('queued','running','completed','failed')",
            name="ck_agent_runs_status",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending','approved','approved_with_edits','rejected','deferred')",
            name="ck_agent_runs_review_status",
        ),
        sa.Index("ix_agent_runs_visit", "visit_id", "created_at"),
        sa.Index("ix_agent_runs_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    visit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("visits.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    scope_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    scope_policy_version: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="v1"
    )
    status: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="queued"
    )
    review_status: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="pending"
    )
    input_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    output_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    diff_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    llm_calls: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    llm_usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    llm_cost: Mapped[Decimal | None] = mapped_column(sa.Numeric(12, 4))
    llm_cost_currency: Mapped[str | None] = mapped_column(sa.CHAR(3))
    provider: Mapped[str | None] = mapped_column(sa.String(40))
    model: Mapped[str | None] = mapped_column(sa.String(120))
    prompt_version: Mapped[str | None] = mapped_column(sa.String(20))
    schema_version: Mapped[str | None] = mapped_column(sa.String(20))
    workflow_version: Mapped[str | None] = mapped_column(sa.String(20))
    confidence_policy_version: Mapped[str | None] = mapped_column(sa.String(20))
    fixture_id: Mapped[str | None] = mapped_column(sa.String(80))
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
        onupdate=sa.func.now(),
    )


class AgentEvent(Base):
    __tablename__ = "agent_events"
    __table_args__ = (
        sa.UniqueConstraint(
            "agent_run_id", "event_seq", name="uq_agent_events_run_seq"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_seq: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )


class ExtractionEvidence(Base):
    __tablename__ = "extraction_evidences"
    __table_args__ = (
        sa.CheckConstraint(
            "locator_type IN ('page','paragraph','table_cell','char_range','image_bbox')",
            name="ck_extraction_evidences_locator",
        ),
        sa.Index("ix_extraction_evidences_run", "agent_run_id", "field_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        sa.ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    field_name: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    source_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("attachments.id", ondelete="SET NULL")
    )
    attachment_page_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("attachment_pages.id", ondelete="SET NULL")
    )
    attachment_block_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("attachment_blocks.id", ondelete="SET NULL")
    )
    source_text: Mapped[str | None] = mapped_column(sa.Text)
    locator_type: Mapped[str] = mapped_column(sa.String(20), nullable=False)
    locator_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    confidence_score: Mapped[Decimal | None] = mapped_column(sa.Numeric(4, 3))
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
