"""Customer response contracts."""

import uuid

from pydantic import BaseModel, ConfigDict


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    industry: str | None
    region: str | None
    owner_user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    status: str
    version: int
