"""Audit log read contract."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    before_snapshot: dict[str, Any] | None
    after_snapshot: dict[str, Any] | None
    request_id: str | None
    created_at: datetime
