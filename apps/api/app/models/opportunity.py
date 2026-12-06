"""Opportunity, stage history, provenance and task tables."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

AMOUNT_GROUP_CHECK = (
    "(amount_mode = 'unknown' AND amount_value IS NULL AND amount_min_value IS NULL"
    " AND amount_max_value IS NULL AND amount_currency IS NULL AND amount_is_estimate IS NULL)"
    " OR (amount_mode = 'single' AND amount_value IS NOT NULL AND amount_min_value IS NULL"
    " AND amount_max_value IS NULL AND amount_currency IS NOT NULL"
    " AND amount_is_estimate IS NOT NULL)"
    " OR (amount_mode = 'range' AND amount_value IS NULL AND amount_min_value IS NOT NULL"
    " AND amount_max_value IS NOT NULL AND amount_min_value <= amount_max_value"
    " AND amount_currency IS NOT NULL AND amount_is_estimate IS NOT NULL)"
)

CLOSE_RANGE_CHECK = (
    "(expected_close_start IS NULL AND expected_close_end IS NULL)"
    " OR (expected_close_start IS NOT NULL AND expected_close_end IS NOT NULL"
    " AND expected_close_start <= expected_close_end)"
)


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        sa.CheckConstraint(
            "stage_code IN ('initial_contact','needs_confirmed','solution_demo',"
            "'commercial_negotiation','contract_signed')",
            name="ck_opportunities_stage_code",
        ),
        sa.CheckConstraint(
            "status IN ('open','won','lost','on_hold')", name="ck_opportunities_status"
        ),
        sa.CheckConstraint(
            "amount_mode IN ('unknown','single','range')",
            name="ck_opportunities_amount_mode",
        ),
        sa.CheckConstraint(AMOUNT_GROUP_CHECK, name="ck_opportunities_amount_group"),
        sa.CheckConstraint(
            "expected_close_precision IN "
            "('exact_day','month','quarter','half_year','year','unknown')",
            name="ck_opportunities_close_precision",
        ),
        sa.CheckConstraint(CLOSE_RANGE_CHECK, name="ck_opportunities_close_range"),
        sa.Index("ix_opportunities_customer", "customer_id"),
        sa.Index("ix_opportunities_owner", "owner_user_id"),
        sa.Index("ix_opportunities_team_stage", "team_id", "stage_code"),
        sa.Index("ix_opportunities_deleted_at", "deleted_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="SET NULL")
    )
    stage_code: Mapped[str] = mapped_column(
        sa.String(40), nullable=False, server_default="initial_contact"
    )
    status: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="open"
    )
    amount_mode: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="unknown"
    )
    amount_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(18, 2))
    amount_min_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(18, 2))
    amount_max_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(18, 2))
    amount_currency: Mapped[str | None] = mapped_column(sa.CHAR(3))
    amount_is_estimate: Mapped[bool | None] = mapped_column(sa.Boolean)
    expected_close_start: Mapped[date | None] = mapped_column(sa.Date)
    expected_close_end: Mapped[date | None] = mapped_column(sa.Date)
    expected_close_precision: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="unknown"
    )
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
        onupdate=sa.func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(sa.TIMESTAMP(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )


class OpportunityStageEvent(Base):
    __tablename__ = "opportunity_stage_events"
    __table_args__ = (
        sa.Index("ix_stage_events_opp", "opportunity_id", "changed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False
    )
    from_stage: Mapped[str | None] = mapped_column(sa.String(40))
    to_stage: Mapped[str] = mapped_column(sa.String(40), nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    changed_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
    source_visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("visits.id", ondelete="SET NULL")
    )
    change_reason: Mapped[str | None] = mapped_column(sa.Text)


class OpportunityHistory(Base):
    __tablename__ = "opportunity_history"
    __table_args__ = (
        sa.Index("ix_history_opp", "opportunity_id", "changed_at"),
        sa.Index("ix_history_group", "field_group"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False
    )
    field_group: Mapped[str] = mapped_column(sa.String(40), nullable=False)
    old_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    new_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    changed_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
    source_visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("visits.id", ondelete="SET NULL")
    )
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    review_idempotency_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class OpportunityFieldProvenance(Base):
    __tablename__ = "opportunity_field_provenance"
    __table_args__ = (
        sa.CheckConstraint(
            "source_type IN ('agent','manual')", name="ck_provenance_source_type"
        ),
        sa.Index(
            "ix_provenance_opp_group",
            "opportunity_id",
            "field_group",
            "confirmed_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False
    )
    field_group: Mapped[str] = mapped_column(sa.String(40), nullable=False)
    value_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source_type: Mapped[str] = mapped_column(sa.String(20), nullable=False)
    source_visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("visits.id", ondelete="SET NULL")
    )
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_attachment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_text: Mapped[str | None] = mapped_column(sa.Text)
    input_unit: Mapped[str | None] = mapped_column(sa.String(24))
    anchor_date: Mapped[date | None] = mapped_column(sa.Date)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    confirmed_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )


class FollowupTask(Base):
    __tablename__ = "followup_tasks"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('open','done','cancelled')", name="ck_tasks_status"
        ),
        sa.CheckConstraint(
            "priority IN ('low','normal','high')", name="ck_tasks_priority"
        ),
        sa.UniqueConstraint(
            "idempotency_key", name="followup_tasks_idempotency_key_key"
        ),
        sa.Index("ix_tasks_assignee_status", "assignee_id", "status"),
        sa.Index("ix_tasks_due_at", "due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("opportunities.id", ondelete="CASCADE")
    )
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("visits.id", ondelete="SET NULL")
    )
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    due_at: Mapped[datetime | None] = mapped_column(sa.TIMESTAMP(timezone=True))
    title: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        sa.String(20), nullable=False, server_default="open"
    )
    priority: Mapped[str] = mapped_column(
        sa.String(10), nullable=False, server_default="normal"
    )
    idempotency_key: Mapped[str | None] = mapped_column(sa.String(128))
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
        onupdate=sa.func.now(),
    )
