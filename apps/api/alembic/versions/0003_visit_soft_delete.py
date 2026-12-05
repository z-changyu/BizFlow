"""P1: soft delete for visits.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column("visits", sa.Column("deleted_at", sa.TIMESTAMP(timezone=True)))
    op.add_column("visits", sa.Column("deleted_by", UUID))
    op.create_foreign_key(
        "fk_visits_deleted_by_users",
        "visits",
        "users",
        ["deleted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_visits_active_team_at",
        "visits",
        ["team_id", "visit_at"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_visits_active_team_at", table_name="visits")
    op.drop_constraint("fk_visits_deleted_by_users", "visits", type_="foreignkey")
    op.drop_column("visits", "deleted_by")
    op.drop_column("visits", "deleted_at")
