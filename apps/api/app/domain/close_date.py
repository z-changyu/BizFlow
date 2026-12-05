"""Expected close date group rules (guide 5.5)."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator


class ClosePrecision(StrEnum):
    EXACT_DAY = "exact_day"
    MONTH = "month"
    QUARTER = "quarter"
    HALF_YEAR = "half_year"
    YEAR = "year"
    UNKNOWN = "unknown"


class ExpectedCloseGroup(BaseModel):
    """An atomic expected-close group; start and end travel together."""

    model_config = ConfigDict(extra="forbid")

    start: date | None = None
    end: date | None = None
    precision: ClosePrecision
    source_text: str | None = None
    anchor_date: date | None = None

    @model_validator(mode="after")
    def _validate_group(self) -> "ExpectedCloseGroup":
        if self.precision is ClosePrecision.UNKNOWN:
            if self.start is not None or self.end is not None:
                raise ValueError("unknown 精度下不能提供预计签约日期")
            return self

        if self.start is None or self.end is None:
            raise ValueError("非 unknown 精度必须同时提供 start 和 end")
        if self.start > self.end:
            raise ValueError("预计签约开始日期不能晚于结束日期")
        if self.precision is ClosePrecision.EXACT_DAY and self.start != self.end:
            raise ValueError("exact_day 精度下 start 必须等于 end")
        return self

    def to_columns(self) -> dict:
        return {
            "expected_close_start": self.start,
            "expected_close_end": self.end,
            "expected_close_precision": self.precision.value,
        }

    def to_snapshot(self) -> dict:
        return {
            "start": self.start.isoformat() if self.start else None,
            "end": self.end.isoformat() if self.end else None,
            "precision": self.precision.value,
            "source_text": self.source_text,
            "anchor_date": self.anchor_date.isoformat() if self.anchor_date else None,
        }
