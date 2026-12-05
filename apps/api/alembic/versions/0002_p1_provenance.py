"""P1: field provenance and team hierarchy lookup index.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")
NEW_UUID = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_index("ix_teams_parent_team_id", "teams", ["parent_team_id"])

    op.create_table(
        "opportunity_field_provenance",
        sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID),
        sa.Column(
            "opportunity_id",
            UUID,
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("field_group", sa.String(40), nullable=False),
        sa.Column("value_snapshot", postgresql.JSONB, nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("source_visit_id", UUID, sa.ForeignKey("visits.id", ondelete="SET NULL")),
        sa.Column("agent_run_id", UUID),
        sa.Column("source_attachment_id", UUID),
        sa.Column("evidence_id", UUID),
        sa.Column("source_text", sa.Text),
        sa.Column("input_unit", sa.String(24)),
        sa.Column("anchor_date", sa.Date),
        sa.Column("confirmed_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("confirmed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "source_type IN ('agent','manual')", name="ck_provenance_source_type"
        ),
    )
    op.create_index(
        "ix_provenance_opp_group",
        "opportunity_field_provenance",
        ["opportunity_id", "field_group", "confirmed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_provenance_opp_group", table_name="opportunity_field_provenance"
    )
    op.drop_table("opportunity_field_provenance")
    op.drop_index("ix_teams_parent_team_id", table_name="teams")
