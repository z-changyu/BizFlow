"""Contact request and response contracts."""

import uuid

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


def _strip_name(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("联系人姓名不能为空")
    return stripped


class ContactCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    title: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    decision_role: str | None = Field(default=None, max_length=40)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        return _strip_name(value)


class ContactUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    title: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    decision_role: str | None = Field(default=None, max_length=40)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        return None if value is None else _strip_name(value)

    @model_validator(mode="after")
    def _validate_update(self) -> "ContactUpdate":
        if not self.model_fields_set:
            raise ValueError("没有需要更新的字段")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("联系人姓名不能为空")
        return self


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    name: str
    title: str | None
    email: str | None
    phone: str | None
    decision_role: str | None
