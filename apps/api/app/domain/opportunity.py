"""Opportunity enums and the change payload accepted by the write service."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.amount import AmountGroup
from app.domain.close_date import ExpectedCloseGroup


class StageCode(StrEnum):
    INITIAL_CONTACT = "initial_contact"
    NEEDS_CONFIRMED = "needs_confirmed"
    SOLUTION_DEMO = "solution_demo"
    COMMERCIAL_NEGOTIATION = "commercial_negotiation"
    CONTRACT_SIGNED = "contract_signed"


class OpportunityStatus(StrEnum):
    OPEN = "open"
    WON = "won"
    LOST = "lost"
    ON_HOLD = "on_hold"


class OpportunityChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: OpportunityStatus | None = None
    stage_code: StageCode | None = None
    amount_group: AmountGroup | None = None
    expected_close_group: ExpectedCloseGroup | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("商机名称不能为空")
        return stripped

    def is_empty(self) -> bool:
        return all(
            item is None
            for item in (
                self.name,
                self.status,
                self.stage_code,
                self.amount_group,
                self.expected_close_group,
            )
        )
