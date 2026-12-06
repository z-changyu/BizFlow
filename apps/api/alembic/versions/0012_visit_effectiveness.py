"""P7: visit opportunity link, purpose and method.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "visits",
        sa.Column(
            "opportunity_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.add_column("visits", sa.Column("purpose", sa.String(40), nullable=True))
    op.add_column("visits", sa.Column("method", sa.String(20), nullable=True))
    op.create_foreign_key(
        "fk_visits_opportunity_id_opportunities",
        "visits",
        "opportunities",
        ["opportunity_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_visits_purpose",
        "visits",
        "purpose IS NULL OR purpose IN "
        "('first_contact','needs_confirmed','solution_demo',"
        "'commercial_negotiation','delivery_acceptance','relationship','other')",
    )
    op.create_check_constraint(
        "ck_visits_method",
        "visits",
        "method IS NULL OR method IN "
        "('onsite','remote','phone','email','other')",
    )
    op.create_index("ix_visits_opportunity", "visits", ["opportunity_id"])


def downgrade() -> None:
    op.drop_index("ix_visits_opportunity", table_name="visits")
    op.drop_constraint("ck_visits_method", "visits", type_="check")
    op.drop_constraint("ck_visits_purpose", "visits", type_="check")
    op.drop_constraint(
        "fk_visits_opportunity_id_opportunities",
        "visits",
        type_="foreignkey",
    )
    op.drop_column("visits", "method")
    op.drop_column("visits", "purpose")
    op.drop_column("visits", "opportunity_id")
