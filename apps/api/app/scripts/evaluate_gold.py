"""Evaluate the P5 Gold Dataset against the deterministic diff rules.

Scope: every case feeds its recorded ``raw_output`` through ``build_diff``, so
this harness measures the **rule layer** — field groups, validation errors and
evidence locators — and not live model accuracy. Model-level numbers from the
implementation guide (§11.4) need a real provider run and are reported
separately; ``evaluation_scope`` in the report states this explicitly.

Two thresholds exist to stop the metric from being gamed:
``determined_field_coverage`` fails a dataset that answers everything with
``unknown``, and ``no_evidence_confident_fields`` fails a confident value that
carries no evidence.
"""

import argparse
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.agent.diff import build_diff
from app.agent.schemas import ExtractionResult

ROOT = Path(__file__).resolve().parents[4] / "fixtures" / "gold_v1"

# 客户匹配、金额、签约区间、阶段 are the guide's 关键字段.
CRITICAL_FIELD_PREFIXES = ("customer.", "stage.", "amount.", "expected_close.")

THRESHOLDS = {
    "json_schema_pass_rate": 0.98,
    "normal_field_accuracy": 0.90,
    "critical_field_accuracy": 0.95,
    "evidence_localization_rate": 1.0,
    "determined_field_coverage": 0.60,
    "unknown_accuracy": 0.60,
}


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _is_critical(key: str) -> bool:
    return key.startswith(CRITICAL_FIELD_PREFIXES)


def _is_determined(value: Any) -> bool:
    """A field is determined when it carries a value instead of unknown/None."""
    if value is None:
        return False
    return not (isinstance(value, dict) and value.get("mode") == "unknown")


def _ratio(correct: int, total: int) -> float:
    return round(correct / total, 4) if total else 1.0


def evaluate_case(item: dict[str, Any]) -> tuple[list[tuple[str, bool]], list[dict]]:
    checks: list[tuple[str, bool]] = []
    failures: list[dict] = []
    case_id = item["case_id"]

    try:
        extraction = ExtractionResult.model_validate(item["raw_output"])
    except ValidationError as error:
        checks.append(("schema", False))
        failures.append(
            {
                "case_id": case_id,
                "check": "json_schema",
                "expected": "valid ExtractionResult",
                "actual": error.errors()[:3],
            }
        )
        return checks, failures
    checks.append(("schema", True))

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
    actual = {f"{field.field_group}.{field.field}": field for field in diff.fields}

    expected_opps = int(expected.get("opportunity_candidates", 0))
    checks.append(
        ("opportunity_candidates", len(diff.opportunity_candidates) == expected_opps)
    )
    if len(diff.opportunity_candidates) != expected_opps:
        failures.append(
            {
                "case_id": case_id,
                "check": "opportunity_candidates",
                "expected": expected_opps,
                "actual": len(diff.opportunity_candidates),
            }
        )

    for expected_field in expected["fields"]:
        key = expected_field["key"]
        field = actual.get(key)
        ok = field is not None and (
            _canonical(field.new_value) == _canonical(expected_field["new_value"])
            and field.validation_errors == expected_field["validation_errors"]
        )
        checks.append(("field", ok))
        bucket = "critical" if _is_critical(key) else "normal"
        checks.append((bucket, ok))
        if bucket == "critical" and _is_determined(expected_field["new_value"]):
            # 关键字段准确率只算高置信确定值子集.
            checks.append(("critical_determined", ok))
        if not ok:
            failures.append(
                {
                    "case_id": case_id,
                    "check": key,
                    "expected": {
                        "new_value": expected_field["new_value"],
                        "validation_errors": expected_field["validation_errors"],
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
                    "case_id": case_id,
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
        key = expected_field["key"]
        field = actual.get(key)
        if not _is_determined(value):
            ok = field is not None and _canonical(field.new_value) == _canonical(
                value
            )
            checks.append(("unknown", ok))
        elif not expected_field["validation_errors"]:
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
        "schema": [0, 0],
        "field": [0, 0],
        "normal": [0, 0],
        "critical": [0, 0],
        "critical_determined": [0, 0],
        "evidence": [0, 0],
        "unknown": [0, 0],
        "evidence_required": [0, 0],
        "opportunity_candidates": [0, 0],
    }
    fields_total = 0
    fields_determined = 0
    failures: list[dict] = []
    for path in files:
        item = json.loads(path.read_text(encoding="utf-8"))
        case_checks, case_failures = evaluate_case(item)
        for prefix, ok in case_checks:
            counters[prefix][1] += 1
            if ok:
                counters[prefix][0] += 1
        for expected_field in item["expected"]["fields"]:
            fields_total += 1
            fields_determined += int(_is_determined(expected_field["new_value"]))
        failures.extend(case_failures)

    schema_correct, schema_total = counters["schema"]
    field_correct, field_total = counters["field"]
    normal_correct, normal_total = counters["normal"]
    critical_correct, critical_total = counters["critical"]
    critical_det_correct, critical_det_total = counters["critical_determined"]
    evidence_correct, evidence_total = counters["evidence"]
    unknown_correct, unknown_total = counters["unknown"]
    required_correct, required_total = counters["evidence_required"]
    opp_correct, opp_total = counters["opportunity_candidates"]

    no_evidence_confident_fields = required_total - required_correct
    report: dict[str, Any] = {
        "evaluation_scope": "deterministic_diff_rules",
        "cases": len(files),
        "thresholds": THRESHOLDS,
        "json_schema_pass_rate": _ratio(schema_correct, schema_total),
        "json_schema_failures": schema_total - schema_correct,
        "field_correct": field_correct,
        "field_total": field_total,
        "field_accuracy": _ratio(field_correct, field_total),
        "normal_field_correct": normal_correct,
        "normal_field_total": normal_total,
        "normal_field_accuracy": _ratio(normal_correct, normal_total),
        "critical_field_correct": critical_correct,
        "critical_field_total": critical_total,
        "critical_field_accuracy": _ratio(critical_correct, critical_total),
        "critical_determined_correct": critical_det_correct,
        "critical_determined_total": critical_det_total,
        "critical_determined_accuracy": _ratio(
            critical_det_correct, critical_det_total
        ),
        "critical_unknown_ratio": (
            round(1 - critical_det_total / critical_total, 4)
            if critical_total
            else 0.0
        ),
        "fields_total": fields_total,
        "fields_determined": fields_determined,
        "determined_field_coverage": _ratio(fields_determined, fields_total),
        "evidence_correct": evidence_correct,
        "evidence_total": evidence_total,
        "evidence_localization_rate": _ratio(evidence_correct, evidence_total),
        "no_evidence_confident_fields": no_evidence_confident_fields,
        "unknown_correct": unknown_correct,
        "unknown_total": unknown_total,
        "unknown_accuracy": _ratio(unknown_correct, unknown_total),
        "opportunity_candidate_correct": opp_correct,
        "opportunity_candidate_total": opp_total,
        "failures": failures[:50],
    }
    report["passed"] = (
        report["json_schema_pass_rate"] >= THRESHOLDS["json_schema_pass_rate"]
        and report["normal_field_accuracy"] >= THRESHOLDS["normal_field_accuracy"]
        and report["critical_determined_accuracy"]
        >= THRESHOLDS["critical_field_accuracy"]
        and report["evidence_localization_rate"]
        >= THRESHOLDS["evidence_localization_rate"]
        and report["determined_field_coverage"]
        >= THRESHOLDS["determined_field_coverage"]
        and report["unknown_accuracy"] >= THRESHOLDS["unknown_accuracy"]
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
