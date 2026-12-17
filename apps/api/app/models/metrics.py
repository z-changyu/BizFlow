"""P5 manual baseline metrics."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MetricBaseline(Base):
    __tablename__ = "metric_baselines"
    __table_args__ = (
        sa.Index("ix_metric_baselines_key_time", "metric_key", "collected_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )
    metric_key: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    value: Mapped[Decimal] = mapped_column(sa.Numeric(18, 4), nullable=False)
    unit: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    sample_size: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default="1"
    )
    notes: Mapped[str | None] = mapped_column(sa.Text)
    collected_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )


class MetricTarget(Base):
    """Period targets used by the dashboard goal cards.

    A target is always bound to an explicit period and an explicit scope so the
    achievement rate and the time progress share one denominator.
    """

    __tablename__ = "metric_targets"
    __table_args__ = (
        sa.CheckConstraint(
            "scope_type IN ('global','team','owner')",
            name="ck_metric_targets_scope_type",
        ),
        sa.CheckConstraint(
            "period_end >= period_start",
            name="ck_metric_targets_period_order",
        ),
        sa.CheckConstraint(
            "(scope_type = 'global' AND team_id IS NULL AND owner_user_id IS NULL)"
            " OR (scope_type = 'team' AND team_id IS NOT NULL"
            " AND owner_user_id IS NULL)"
            " OR (scope_type = 'owner' AND owner_user_id IS NOT NULL)",
            name="ck_metric_targets_scope_columns",
        ),
        sa.Index(
            "ix_metric_targets_lookup",
            "metric_key",
            "scope_type",
            "period_start",
            "period_end",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )
    metric_key: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    scope_type: Mapped[str] = mapped_column(sa.String(20), nullable=False)
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("teams.id", ondelete="CASCADE")
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE")
    )
    period_start: Mapped[date] = mapped_column(sa.Date, nullable=False)
    period_end: Mapped[date] = mapped_column(sa.Date, nullable=False)
    target_value: Mapped[Decimal] = mapped_column(sa.Numeric(18, 4), nullable=False)
    unit: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(sa.Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True),
        nullable=False,
        server_default=sa.text("now()"),
        onupdate=sa.func.now(),
    )
