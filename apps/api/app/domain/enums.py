"""Enums shared by request schemas and route filters."""

from enum import StrEnum


class CustomerStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class VisitStatus(StrEnum):
    PLANNED = "planned"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class VisitPurpose(StrEnum):
    FIRST_CONTACT = "first_contact"
    NEEDS_CONFIRMED = "needs_confirmed"
    SOLUTION_DEMO = "solution_demo"
    COMMERCIAL_NEGOTIATION = "commercial_negotiation"
    DELIVERY_ACCEPTANCE = "delivery_acceptance"
    RELATIONSHIP = "relationship"
    OTHER = "other"


class VisitMethod(StrEnum):
    ONSITE = "onsite"
    REMOTE = "remote"
    PHONE = "phone"
    EMAIL = "email"
    OTHER = "other"


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"


class TaskPriority(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
