"""Customer request and response contracts."""

import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.enums import CustomerStatus


def _strip_name(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("客户名称不能为空")
    return stripped


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=80)
    region: str | None = Field(default=None, max_length=80)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_name(value)


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=80)
    region: str | None = Field(default=None, max_length=80)
    status: CustomerStatus | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return None if value is None else _strip_name(value)

    @model_validator(mode="after")
    def _validate_update(self) -> "CustomerUpdate":
        changed = set(self.model_fields_set) - {"base_version"}
        if not changed:
            raise ValueError("没有需要更新的字段")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("客户名称不能为空")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("客户状态不能为空")
        return self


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
