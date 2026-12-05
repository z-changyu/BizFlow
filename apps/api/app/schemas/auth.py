"""Auth request and response contracts."""

import uuid

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    role_code: str
    team_id: uuid.UUID | None


class AuthResponse(BaseModel):
    user: UserOut
    csrf_token: str


class LogoutResponse(BaseModel):
    status: str = "ok"
