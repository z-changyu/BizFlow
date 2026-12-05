"""Request-scoped identity objects."""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str
    name: str
    role_id: uuid.UUID
    role_code: str
    team_id: uuid.UUID | None
    session_id: uuid.UUID
    session_token: str


@dataclass(frozen=True)
class Principal:
    user: CurrentUser
    scope_type: str
