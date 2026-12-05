from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.amount import AmountGroup


def test_single_amount_normalizes_currency_and_snapshot() -> None:
    group = AmountGroup(
        mode="single",
        value="800000.00",
        currency="cny",
        is_estimate=True,
        input_unit="ten_thousand",
        source_text="约 80 万",
    )

    assert group.currency == "CNY"
    assert group.to_columns()["amount_value"] == Decimal("800000.00")
    assert group.to_snapshot()["value"] == "800000.00"
    assert group.to_snapshot()["source_text"] == "约 80 万"


def test_range_amount_accepts_min_and_max_aliases() -> None:
    group = AmountGroup(
        mode="range",
        min="800000",
        max="1000000",
        currency="CNY",
        is_estimate=True,
    )

    assert group.min_value == Decimal("800000.00")
    assert group.max_value == Decimal("1000000.00")
    assert group.to_columns()["amount_value"] is None


def test_unknown_amount_only_keeps_provenance() -> None:
    group = AmountGroup(mode="unknown", source_text="预算待确认")

    columns = group.to_columns()
    assert columns["amount_mode"] == "unknown"
    assert columns["amount_value"] is None
    assert columns["amount_currency"] is None
    assert group.to_snapshot()["source_text"] == "预算待确认"


@pytest.mark.parametrize(
    "payload",
    [
        {"mode": "single", "value": "800000", "is_estimate": True},
        {"mode": "single", "value": "800000", "currency": "CNY"},
        {
            "mode": "single",
            "value": "800000",
            "currency": "CNY",
            "is_estimate": True,
            "min": "1",
        },
        {"mode": "range", "min": "100", "max": "50", "currency": "CNY", "is_estimate": True},
        {
            "mode": "range",
            "value": "100",
            "min": "100",
            "max": "200",
            "currency": "CNY",
            "is_estimate": True,
        },
        {"mode": "unknown", "value": "100"},
        {"mode": "unknown", "currency": "CNY"},
        {"mode": "single", "value": "0", "currency": "CNY", "is_estimate": True},
        {"mode": "single", "value": "-1", "currency": "CNY", "is_estimate": True},
        {"mode": "single", "value": "1.234", "currency": "CNY", "is_estimate": True},
        {
            "mode": "single",
            "value": "10000000000000000",
            "currency": "CNY",
            "is_estimate": True,
        },
        {"mode": "single", "value": "100", "currency": "RMB1", "is_estimate": True},
    ],
)
def test_invalid_amount_groups_are_rejected(payload: dict) -> None:
    with pytest.raises(ValidationError):
        AmountGroup(**payload)
