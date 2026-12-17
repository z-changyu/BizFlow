"""Guard rails for the ORM metadata that Alembic compares against."""

from sqlalchemy import CheckConstraint

import app.models  # noqa: F401
from app.db.base import Base

EXPECTED_TABLES = {
    "agent_events",
    "agent_runs",
    "attachment_blocks",
    "attachment_pages",
    "attachments",
    "audit_logs",
    "contacts",
    "customers",
    "extraction_evidences",
    "followup_tasks",
    "idempotency_records",
    "notifications",
    "metric_baselines",
    "metric_targets",
    "opportunities",
    "opportunity_field_provenance",
    "opportunity_history",
    "opportunity_stage_events",
    "outbox_events",
    "permissions",
    "role_permissions",
    "roles",
    "teams",
    "user_sessions",
    "users",
    "visits",
}


def test_metadata_covers_migration_scope() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_amount_group_is_enforced_by_a_named_check() -> None:
    constraints = {
        constraint.name
        for constraint in Base.metadata.tables["opportunities"].constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert "ck_opportunities_amount_group" in constraints


def test_provenance_requires_known_source_type() -> None:
    constraints = {
        constraint.name
        for constraint in Base.metadata.tables["opportunity_field_provenance"].constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert "ck_provenance_source_type" in constraints
