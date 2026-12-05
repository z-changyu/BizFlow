"""Import every model so Alembic and the test suite see the full metadata."""

from app.models.audit import AuditLog
from app.models.crm import Contact, Customer, Visit
from app.models.identity import (
    Permission,
    Role,
    RolePermission,
    Team,
    User,
    UserSession,
)
from app.models.opportunity import (
    FollowupTask,
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    OpportunityStageEvent,
)

__all__ = [
    "AuditLog",
    "Contact",
    "Customer",
    "FollowupTask",
    "Opportunity",
    "OpportunityFieldProvenance",
    "OpportunityHistory",
    "OpportunityStageEvent",
    "Permission",
    "Role",
    "RolePermission",
    "Team",
    "User",
    "UserSession",
    "Visit",
]
