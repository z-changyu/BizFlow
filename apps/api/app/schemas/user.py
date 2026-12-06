"""User summary contracts."""

import uuid

from pydantic import BaseModel


class UserSummary(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role_code: str
    team_id: uuid.UUID | None


class UserAdminUpdate(BaseModel):
    role_code: str | None = None
    team_id: uuid.UUID | None = None
