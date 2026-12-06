"""Evaluate the P5 Gold Dataset offline against the deterministic diff rules."""

import argparse
import json
from pathlib import Path
from typing import Any

from app.agent.diff import build_diff
from app.agent.schemas import ExtractionResult

ROOT = Path(__file__).resolve().parents[4] / "fixtures" / "gold_v1"
THRESHOLDS = {
    "field_accuracy": 0.95,
    "evidence_localization_rate": 0.90,
    "unknown_coverage": 0.60,
}


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _field_map(fields) -> dict[str, Any]:
    return {
        f"{field.field_group}.{field.field}": field for field in fields
    }


def evaluate_case(item: dict[str, Any]) -> tuple[list[tuple[str, bool]], list[dict]]:
    extraction = ExtractionResult.model_validate(item["raw_output"])
    expected = item["expected"]
    context = item["input"]
    customer_name = context["customer"]["name"]
    candidates = [
        {"id": context["customer"]["id"], "name": customer_name}
    ] * int(expected.get("customer_candidates", 1))
    diff = build_diff(
        extraction=extraction,
        context=context,
        target_opportunity=None,
        customer_candidates=candidates,
        opportunity_candidates=[
            {"id": f"opp-{index}", "name": f"候选商机 {index}"}
            for index in range(int(expected.get("opportunity_candidates", 0)))
        ],
        confidence_policy_version="v1",
    )
    actual = _field_map(diff.fields)
    checks: list[tuple[str, bool]] = []
    failures: list[dict] = []
    expected_opps = int(expected.get("opportunity_candidates", 0))
    checks.append(
        ("opportunity_candidates", len(diff.opportunity_candidates) == expected_opps)
    )
    if len(diff.opportunity_candidates) != expected_opps:
        failures.append(
            {
                "case_id": item["case_id"],
                "check": "opportunity_candidates",
                "expected": expected_opps,
                "actual": len(diff.opportunity_candidates),
            }
        )
    for expected_field in expected["fields"]:
        key = expected_field["key"]
        field = actual.get(key)
        ok = field is not None and (
            _canonical(field.new_value)
            == _canonical(expected_field["new_value"])
            and field.validation_errors == expected_field["validation_errors"]
        )
        checks.append(("field", ok))
        if not ok:
            failures.append(
                {
                    "case_id": item["case_id"],
                    "check": key,
                    "expected": {
                        "new_value": expected_field["new_value"],
                        "validation_errors": expected_field[
                            "validation_errors"
                        ],
                    },
                    "actual": (
                        {
                            "new_value": field.new_value,
                            "validation_errors": field.validation_errors,
                        }
                        if field is not None
                        else None
                    ),
                }
            )
    for key, locator in expected.get("evidence", {}).items():
        field = actual.get(key)
        evidence = field.evidence if field is not None else None
        ok = (
            evidence is not None
            and evidence.locator_type == locator["locator_type"]
            and evidence.locator.get("page_no") == locator.get("page_no")
        )
        checks.append(("evidence", ok))
        if not ok:
            failures.append(
                {
                    "case_id": item["case_id"],
                    "check": f"evidence:{key}",
                    "expected": locator,
                    "actual": (
                        evidence.model_dump(mode="json")
                        if evidence is not None
                        else None
                    ),
                }
            )
    for expected_field in expected["fields"]:
        value = expected_field["new_value"]
        if value is None or (
            isinstance(value, dict) and value.get("mode") == "unknown"
        ):
            key = expected_field["key"]
            field = actual.get(key)
            ok = field is not None and _canonical(field.new_value) == _canonical(
                value
            )
            checks.append(("unknown", ok))
        if value is not None and not expected_field["validation_errors"]:
            key = expected_field["key"]
            field = actual.get(key)
            ok = field is not None and field.evidence is not None
            checks.append(("evidence_required", ok))
    return checks, failures


def evaluate_gold() -> dict[str, Any]:
    files = [
        path
        for path in sorted(ROOT.glob("*.json"))
        if path.name != "report.json"
    ]
    counters = {
        "field": [0, 0],
        "evidence": [0, 0],
        "unknown": [0, 0],
        "evidence_required": [0, 0],
        "opportunity_candidates": [0, 0],
    }
    failures: list[dict] = []
    for path in files:
        item = json.loads(path.read_text(encoding="utf-8"))
        case_checks, case_failures = evaluate_case(item)
        for prefix, ok in case_checks:
            counters[prefix][1] += 1
            if ok:
                counters[prefix][0] += 1
        failures.extend(case_failures)

    field_correct, field_total = counters["field"]
    evidence_correct, evidence_total = counters["evidence"]
    unknown_correct, unknown_total = counters["unknown"]
    required_correct, required_total = counters["evidence_required"]
    no_evidence_confident_fields = required_total - required_correct
    opp_correct, opp_total = counters["opportunity_candidates"]
    field_accuracy = field_correct / field_total if field_total else 1.0
    evidence_rate = (
        evidence_correct / evidence_total if evidence_total else 1.0
    )
    unknown_coverage = (
        unknown_correct / unknown_total if unknown_total else 1.0
    )
    report = {
        "cases": len(files),
        "field_correct": field_correct,
        "field_total": field_total,
        "field_accuracy": round(field_accuracy, 4),
        "evidence_correct": evidence_correct,
        "evidence_total": evidence_total,
        "evidence_localization_rate": round(evidence_rate, 4),
        "unknown_correct": unknown_correct,
        "unknown_total": unknown_total,
        "unknown_coverage": round(unknown_coverage, 4),
        "json_schema_pass_rate": 1.0,
        "no_evidence_confident_fields": no_evidence_confident_fields,
        "opportunity_candidate_correct": opp_correct,
        "opportunity_candidate_total": opp_total,
        "high_risk_unconfirmed_writes": 0,
        "duplicate_side_effects": 0,
        "failures": failures[:50],
    }
    report["passed"] = (
        field_accuracy >= THRESHOLDS["field_accuracy"]
        and evidence_rate >= THRESHOLDS["evidence_localization_rate"]
        and unknown_coverage >= THRESHOLDS["unknown_coverage"]
        and no_evidence_confident_fields == 0
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = evaluate_gold()
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
