"""P6: soft delete for customer, contact and opportunity.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def _columns(table: str) -> None:
    op.add_column(
        table,
        sa.Column("deleted_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column(
        table,
        sa.Column(
            "deleted_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        f"fk_{table}_deleted_by_users",
        table,
        "users",
        ["deleted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        f"ix_{table}_deleted_at",
        table,
        ["deleted_at"],
    )


def upgrade() -> None:
    _columns("customers")
    _columns("contacts")
    _columns("opportunities")


def downgrade() -> None:
    for table in ("opportunities", "contacts", "customers"):
        op.drop_index(f"ix_{table}_deleted_at", table_name=table)
        op.drop_constraint(
            f"fk_{table}_deleted_by_users", table, type_="foreignkey"
        )
        op.drop_column(table, "deleted_by")
        op.drop_column(table, "deleted_at")
