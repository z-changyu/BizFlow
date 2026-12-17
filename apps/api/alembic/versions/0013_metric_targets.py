"""Dashboard goal targets for achievement and time progress.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "metric_targets",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("metric_key", sa.String(80), nullable=False),
        sa.Column("scope_type", sa.String(20), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("period_start", sa.Date, nullable=False),
        sa.Column("period_end", sa.Date, nullable=False),
        sa.Column("target_value", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"], ["users.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], ondelete="SET NULL"
        ),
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
    )
    op.create_index(
        "ix_metric_targets_lookup",
        "metric_targets",
        ["metric_key", "scope_type", "period_start", "period_end"],
    )


def downgrade() -> None:
    op.drop_index("ix_metric_targets_lookup", table_name="metric_targets")
    op.drop_table("metric_targets")
