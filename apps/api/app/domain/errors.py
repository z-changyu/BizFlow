"""Domain exceptions mapped to the API error envelope."""

from typing import Any


class DomainError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, details: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.message = message
        self.details = details


class FieldGroupValidationError(DomainError):
    status_code = 422
    code = "validation_failed"


class EntityNotFoundError(DomainError):
    status_code = 404
    code = "not_found"


class PermissionDeniedError(DomainError):
    status_code = 403
    code = "forbidden"


class OpportunityNotFoundError(EntityNotFoundError):
    pass


class VersionConflictError(DomainError):
    status_code = 409
    code = "conflict"


class ReviewStateError(DomainError):
    status_code = 409
    code = "review_state_conflict"


class IdempotencyConflictError(DomainError):
    status_code = 409
    code = "idempotency_conflict"


class OutboxStateError(DomainError):
    status_code = 409
    code = "outbox_state_conflict"
