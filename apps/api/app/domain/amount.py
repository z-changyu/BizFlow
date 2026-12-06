"""Amount field-group rules (guide 5.4)."""

import re
from decimal import Decimal
from enum import StrEnum

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")
MAX_AMOUNT = Decimal("9999999999999999.99")
CENT = Decimal("0.01")


class AmountMode(StrEnum):
    UNKNOWN = "unknown"
    SINGLE = "single"
    RANGE = "range"


class AmountGroup(BaseModel):
    """An atomic amount group; partial updates are rejected by design."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    mode: AmountMode
    value: Decimal | None = None
    min_value: Decimal | None = Field(
        default=None, validation_alias=AliasChoices("min_value", "min")
    )
    max_value: Decimal | None = Field(
        default=None, validation_alias=AliasChoices("max_value", "max")
    )
    currency: str | None = None
    is_estimate: bool | None = None
    input_unit: str | None = Field(default=None, max_length=24)
    source_text: str | None = None

    @field_validator("currency")
    @classmethod
    def _normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not CURRENCY_PATTERN.match(normalized):
            raise ValueError("币种必须是 3 位 ISO 4217 代码")
        return normalized

    @field_validator("value", "min_value", "max_value")
    @classmethod
    def _validate_amount(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        if not value.is_finite():
            raise ValueError("金额必须是有限数字")
        exponent = value.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -2:
            raise ValueError("金额最多保留两位小数")
        if value <= 0:
            raise ValueError("金额必须大于 0")
        if value > MAX_AMOUNT:
            raise ValueError("金额超出 NUMERIC(18,2) 范围")
        return value.quantize(CENT)

    @model_validator(mode="after")
    def _validate_group(self) -> "AmountGroup":
        if self.mode is AmountMode.UNKNOWN:
            if any(
                item is not None
                for item in (
                    self.value,
                    self.min_value,
                    self.max_value,
                    self.currency,
                    self.is_estimate,
                )
            ):
                raise ValueError("unknown 模式下金额、币种和估算标记必须为空")
            return self

        if self.currency is None:
            raise ValueError("single/range 模式必须提供币种")
        if self.is_estimate is None:
            raise ValueError("single/range 模式必须提供是否估算")

        if self.mode is AmountMode.SINGLE:
            if self.value is None:
                raise ValueError("single 模式必须提供 value")
            if self.min_value is not None or self.max_value is not None:
                raise ValueError("single 模式不能提供 min/max")
            return self

        if self.value is not None:
            raise ValueError("range 模式不能提供 value")
        if self.min_value is None or self.max_value is None:
            raise ValueError("range 模式必须同时提供 min 和 max")
        if self.min_value > self.max_value:
            raise ValueError("金额区间的最小值不能大于最大值")
        return self

    def to_columns(self) -> dict:
        return {
            "amount_mode": self.mode.value,
            "amount_value": self.value,
            "amount_min_value": self.min_value,
            "amount_max_value": self.max_value,
            "amount_currency": self.currency,
            "amount_is_estimate": self.is_estimate,
        }

    def to_snapshot(self) -> dict:
        def decimal_str(value: Decimal | None) -> str | None:
            return str(value) if value is not None else None

        return {
            "mode": self.mode.value,
            "value": decimal_str(self.value),
            "min_value": decimal_str(self.min_value),
            "max_value": decimal_str(self.max_value),
            "currency": self.currency,
            "is_estimate": self.is_estimate,
            "input_unit": self.input_unit,
            "source_text": self.source_text,
        }
