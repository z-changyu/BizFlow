"""P5 Gold Dataset quality gate."""

from app.scripts.evaluate_gold import evaluate_gold


def test_gold_dataset_meets_thresholds() -> None:
    report = evaluate_gold()

    assert report["cases"] == 30
    assert report["field_accuracy"] >= 0.95
    assert report["evidence_localization_rate"] >= 0.90
    assert report["unknown_coverage"] >= 0.60
    assert report["json_schema_pass_rate"] == 1.0
    assert report["no_evidence_confident_fields"] == 0
    assert report["high_risk_unconfirmed_writes"] == 0
    assert report["duplicate_side_effects"] == 0
    assert report["passed"] is True
    assert report["failures"] == []
