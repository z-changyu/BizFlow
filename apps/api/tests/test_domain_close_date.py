from datetime import date

import pytest
from pydantic import ValidationError

from app.domain.close_date import ExpectedCloseGroup


def test_half_year_group_keeps_source_and_anchor() -> None:
    group = ExpectedCloseGroup(
        start="2027-01-01",
        end="2027-06-30",
        precision="half_year",
        source_text="明年上半年",
        anchor_date="2026-12-04",
    )

    columns = group.to_columns()
    assert columns["expected_close_start"] == date(2027, 1, 1)
    assert columns["expected_close_end"] == date(2027, 6, 30)
    assert columns["expected_close_precision"] == "half_year"
    assert group.to_snapshot()["anchor_date"] == "2026-12-04"


def test_unknown_group_has_no_dates() -> None:
    group = ExpectedCloseGroup(precision="unknown", source_text="待确认")

    assert group.to_columns()["expected_close_start"] is None
    assert group.to_columns()["expected_close_end"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"precision": "unknown", "start": "2027-01-01", "end": "2027-06-30"},
        {"precision": "half_year", "start": "2027-01-01"},
        {"precision": "half_year", "start": "2027-07-01", "end": "2027-01-01"},
        {"precision": "exact_day", "start": "2027-01-01", "end": "2027-01-02"},
        {"precision": "quarter"},
    ],
)
def test_invalid_close_groups_are_rejected(payload: dict) -> None:
    with pytest.raises(ValidationError):
        ExpectedCloseGroup(**payload)
