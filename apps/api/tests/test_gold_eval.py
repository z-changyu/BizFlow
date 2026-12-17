"""P5 Gold Dataset quality gate.

The harness measures the deterministic diff rules over recorded model output;
live model accuracy is out of scope here and stated in the report itself.
"""

from app.scripts.evaluate_gold import THRESHOLDS, evaluate_gold


def test_gold_dataset_meets_thresholds() -> None:
    report = evaluate_gold()

    assert report["cases"] == 42
    assert report["evaluation_scope"] == "deterministic_diff_rules"
    assert report["json_schema_failures"] == 0
    assert report["json_schema_pass_rate"] >= THRESHOLDS["json_schema_pass_rate"]
    assert report["normal_field_accuracy"] >= THRESHOLDS["normal_field_accuracy"]
    assert (
        report["critical_determined_accuracy"]
        >= THRESHOLDS["critical_field_accuracy"]
    )
    assert report["evidence_localization_rate"] == 1.0
    assert report["unknown_accuracy"] >= THRESHOLDS["unknown_accuracy"]
    assert report["no_evidence_confident_fields"] == 0
    assert report["passed"] is True
    assert report["failures"] == []


def test_gold_dataset_cannot_pass_by_answering_unknown_everywhere() -> None:
    report = evaluate_gold()

    # Coverage is what stops an all-unknown dataset from passing.
    assert report["fields_total"] == 108
    assert report["fields_determined"] == 93
    assert report["determined_field_coverage"] >= THRESHOLDS[
        "determined_field_coverage"
    ]
    # The unknown share of critical fields is reported next to the accuracy.
    assert 0.0 <= report["critical_unknown_ratio"] < 1.0
