"""P0 baseline: single-tenant identity, core business tables and audit trail.

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
NOW = sa.text("now()")
NEW_UUID = sa.text("gen_random_uuid()")

STAGE_CODES = (
    "initial_contact",
    "needs_confirmed",
    "solution_demo",
    "commercial_negotiation",
    "contract_signed",
)
OPP_STATUS = ("open", "won", "lost", "on_hold")
AMOUNT_MODES = ("unknown", "single", "range")


def _id() -> sa.Column:
    return sa.Column("id", UUID, primary_key=True, server_default=NEW_UUID)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "teams",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("parent_team_id", UUID, sa.ForeignKey("teams.id", ondelete="SET NULL")),
        sa.Column("manager_user_id", UUID),
        *_timestamps(),
    )

    op.create_table(
        "roles",
        _id(),
        sa.Column("role_code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(80), nullable=False),
        *_timestamps(),
    )

    op.create_table(
        "permissions",
        _id(),
        sa.Column("permission_key", sa.String(80), nullable=False, unique=True),
        sa.Column("description", sa.String(200)),
    )

    op.create_table(
        "users",
        _id(),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("role_id", UUID, sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("team_id", UUID, sa.ForeignKey("teams.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        *_timestamps(),
        sa.CheckConstraint("status IN ('active','disabled')", name="ck_users_status"),
    )
    op.create_index("ix_users_team_id", "users", ["team_id"])
    op.create_index("ix_users_role_id", "users", ["role_id"])

    op.execute(
        "ALTER TABLE teams ADD CONSTRAINT fk_teams_manager_user "
        "FOREIGN KEY (manager_user_id) REFERENCES users(id) ON DELETE SET NULL"
    )

    op.create_table(
        "user_sessions",
        _id(),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.create_table(
        "role_permissions",
        sa.Column("role_id", UUID, sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "permission_key",
            sa.String(80),
            sa.ForeignKey("permissions.permission_key", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("scope_type", sa.String(20), nullable=False, server_default="own"),
        sa.CheckConstraint(
            "scope_type IN ('own','team','team_and_children','all')", name="ck_role_permissions_scope"
        ),
    )

    op.create_table(
        "customers",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("industry", sa.String(80)),
        sa.Column("region", sa.String(80)),
        sa.Column("owner_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("team_id", UUID, sa.ForeignKey("teams.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        *_timestamps(),
        sa.CheckConstraint("status IN ('active','inactive')", name="ck_customers_status"),
    )
    op.create_index("ix_customers_owner", "customers", ["owner_user_id"])
    op.create_index("ix_customers_team", "customers", ["team_id"])
    op.create_index("ix_customers_name", "customers", ["name"])

    op.create_table(
        "contacts",
        _id(),
        sa.Column("customer_id", UUID, sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("title", sa.String(120)),
        sa.Column("email", sa.String(255)),
        sa.Column("phone", sa.String(64)),
        sa.Column("decision_role", sa.String(40)),
        *_timestamps(),
    )
    op.create_index("ix_contacts_customer", "contacts", ["customer_id"])

    op.create_table(
        "visits",
        _id(),
        sa.Column("customer_id", UUID, sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("primary_contact_id", UUID, sa.ForeignKey("contacts.id", ondelete="SET NULL")),
        sa.Column("owner_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("team_id", UUID, sa.ForeignKey("teams.id", ondelete="SET NULL")),
        sa.Column("visit_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("raw_notes", sa.Text),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        *_timestamps(),
        sa.CheckConstraint("status IN ('planned','completed','cancelled')", name="ck_visits_status"),
    )
    op.create_index("ix_visits_customer", "visits", ["customer_id"])
    op.create_index("ix_visits_owner", "visits", ["owner_user_id"])
    op.create_index("ix_visits_visit_at", "visits", ["visit_at"])

    op.create_table(
        "opportunities",
        _id(),
        sa.Column("customer_id", UUID, sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("owner_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("team_id", UUID, sa.ForeignKey("teams.id", ondelete="SET NULL")),
        sa.Column("stage_code", sa.String(40), nullable=False, server_default="initial_contact"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("amount_mode", sa.String(20), nullable=False, server_default="unknown"),
        sa.Column("amount_value", sa.Numeric(18, 2)),
        sa.Column("amount_min_value", sa.Numeric(18, 2)),
        sa.Column("amount_max_value", sa.Numeric(18, 2)),
        sa.Column("amount_currency", sa.CHAR(3)),
        sa.Column("amount_is_estimate", sa.Boolean),
        sa.Column("expected_close_start", sa.Date),
        sa.Column("expected_close_end", sa.Date),
        sa.Column("expected_close_precision", sa.String(20), nullable=False, server_default="unknown"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        *_timestamps(),
        sa.CheckConstraint(
            "stage_code IN ('initial_contact','needs_confirmed','solution_demo',"
            "'commercial_negotiation','contract_signed')",
            name="ck_opportunities_stage_code",
        ),
        sa.CheckConstraint("status IN ('open','won','lost','on_hold')", name="ck_opportunities_status"),
        sa.CheckConstraint("amount_mode IN ('unknown','single','range')", name="ck_opportunities_amount_mode"),
        sa.CheckConstraint(
            "(amount_mode = 'unknown' AND amount_value IS NULL AND amount_min_value IS NULL"
            " AND amount_max_value IS NULL AND amount_currency IS NULL AND amount_is_estimate IS NULL)"
            " OR (amount_mode = 'single' AND amount_value IS NOT NULL AND amount_min_value IS NULL"
            " AND amount_max_value IS NULL AND amount_currency IS NOT NULL AND amount_is_estimate IS NOT NULL)"
            " OR (amount_mode = 'range' AND amount_value IS NULL AND amount_min_value IS NOT NULL"
            " AND amount_max_value IS NOT NULL AND amount_min_value <= amount_max_value"
            " AND amount_currency IS NOT NULL AND amount_is_estimate IS NOT NULL)",
            name="ck_opportunities_amount_group",
        ),
        sa.CheckConstraint(
            "expected_close_precision IN ('exact_day','month','quarter','half_year','year','unknown')",
            name="ck_opportunities_close_precision",
        ),
        sa.CheckConstraint(
            "(expected_close_start IS NULL AND expected_close_end IS NULL)"
            " OR (expected_close_start IS NOT NULL AND expected_close_end IS NOT NULL"
            " AND expected_close_start <= expected_close_end)",
            name="ck_opportunities_close_range",
        ),
    )
    op.create_index("ix_opportunities_customer", "opportunities", ["customer_id"])
    op.create_index("ix_opportunities_owner", "opportunities", ["owner_user_id"])
    op.create_index("ix_opportunities_team_stage", "opportunities", ["team_id", "stage_code"])

    op.create_table(
        "opportunity_stage_events",
        _id(),
        sa.Column("opportunity_id", UUID, sa.ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_stage", sa.String(40)),
        sa.Column("to_stage", sa.String(40), nullable=False),
        sa.Column("changed_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("changed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.Column("source_visit_id", UUID, sa.ForeignKey("visits.id", ondelete="SET NULL")),
        sa.Column("change_reason", sa.Text),
    )
    op.create_index("ix_stage_events_opp", "opportunity_stage_events", ["opportunity_id", "changed_at"])

    op.create_table(
        "opportunity_history",
        _id(),
        sa.Column("opportunity_id", UUID, sa.ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_group", sa.String(40), nullable=False),
        sa.Column("old_snapshot", postgresql.JSONB),
        sa.Column("new_snapshot", postgresql.JSONB),
        sa.Column("changed_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("changed_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
        sa.Column("source_visit_id", UUID, sa.ForeignKey("visits.id", ondelete="SET NULL")),
        sa.Column("agent_run_id", UUID),
        sa.Column("review_idempotency_id", UUID),
    )
    op.create_index("ix_history_opp", "opportunity_history", ["opportunity_id", "changed_at"])
    op.create_index("ix_history_group", "opportunity_history", ["field_group"])

    op.create_table(
        "followup_tasks",
        _id(),
        sa.Column("opportunity_id", UUID, sa.ForeignKey("opportunities.id", ondelete="CASCADE")),
        sa.Column("visit_id", UUID, sa.ForeignKey("visits.id", ondelete="SET NULL")),
        sa.Column("assignee_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("due_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(10), nullable=False, server_default="normal"),
        sa.Column("idempotency_key", sa.String(128), unique=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('open','done','cancelled')", name="ck_tasks_status"),
        sa.CheckConstraint("priority IN ('low','normal','high')", name="ck_tasks_priority"),
    )
    op.create_index("ix_tasks_assignee_status", "followup_tasks", ["assignee_id", "status"])
    op.create_index("ix_tasks_due_at", "followup_tasks", ["due_at"])

    op.create_table(
        "audit_logs",
        _id(),
        sa.Column("actor_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(60), nullable=False),
        sa.Column("entity_id", UUID),
        sa.Column("before_snapshot", postgresql.JSONB),
        sa.Column("after_snapshot", postgresql.JSONB),
        sa.Column("request_id", sa.String(64)),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_index("ix_audit_entity", "audit_logs", ["entity_type", "entity_id"])
    op.create_index("ix_audit_created", "audit_logs", ["created_at"])


def downgrade() -> None:
    for table in (
        "audit_logs",
        "followup_tasks",
        "opportunity_history",
        "opportunity_stage_events",
        "opportunities",
        "visits",
        "contacts",
        "customers",
        "role_permissions",
        "user_sessions",
    ):
        op.drop_table(table)
    op.execute("ALTER TABLE teams DROP CONSTRAINT IF EXISTS fk_teams_manager_user")
    for table in ("users", "permissions", "roles", "teams"):
        op.drop_table(table)
