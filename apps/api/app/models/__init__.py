"""Import every model so Alembic and the test suite see the full metadata."""

from app.models.agent import AgentEvent, AgentRun, ExtractionEvidence
from app.models.attachment import Attachment, AttachmentBlock, AttachmentPage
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
from app.models.metrics import MetricBaseline, MetricTarget
from app.models.opportunity import (
    FollowupTask,
    Opportunity,
    OpportunityFieldProvenance,
    OpportunityHistory,
    OpportunityStageEvent,
)
from app.models.review import IdempotencyRecord, Notification, OutboxEvent

__all__ = [
    "AgentEvent",
    "AgentRun",
    "Attachment",
    "AttachmentBlock",
    "AttachmentPage",
    "AuditLog",
    "Contact",
    "Customer",
    "ExtractionEvidence",
    "FollowupTask",
    "IdempotencyRecord",
    "MetricBaseline",
    "MetricTarget",
    "Notification",
    "Opportunity",
    "OpportunityFieldProvenance",
    "OpportunityHistory",
    "OpportunityStageEvent",
    "OutboxEvent",
    "Permission",
    "Role",
    "RolePermission",
    "Team",
    "User",
    "UserSession",
    "Visit",
]
