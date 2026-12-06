"""Team and role admin contracts."""

import uuid

from pydantic import BaseModel, Field


class TeamOut(BaseModel):
    id: uuid.UUID
    name: str
    parent_team_id: uuid.UUID | None
    manager_user_id: uuid.UUID | None
    member_count: int = 0


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_team_id: uuid.UUID | None = None
    manager_user_id: uuid.UUID | None = None


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_team_id: uuid.UUID | None = None
    manager_user_id: uuid.UUID | None = None


class RoleOut(BaseModel):
    id: uuid.UUID
    role_code: str
    name: str
