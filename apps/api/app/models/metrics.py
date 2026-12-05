"""P5 manual baseline metrics."""

from __future__ import annotations

import uuid
from datetime import datetime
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
