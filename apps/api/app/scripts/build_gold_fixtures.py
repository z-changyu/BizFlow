"""Generate the P5 Gold Dataset (30 deterministic extraction cases)."""

# mypy: disable-error-code="arg-type,assignment,dict-item"

import json
from pathlib import Path

from app.domain.amount import AmountGroup
from app.domain.close_date import ExpectedCloseGroup

ROOT = Path(__file__).resolve().parents[4] / "fixtures" / "gold_v1"
ATTACHMENT_ID = "00000000-0000-0000-0000-000000000001"
CUSTOMER_ID = "00000000-0000-0000-0000-0000000000c1"


def evidence() -> dict:
    return {
        "attachment_id": ATTACHMENT_ID,
        "locator_type": "page",
        "locator": {"page_no": 1},
        "source_text": "客户确认需求，预算与签约计划见纪要。",
    }


def amount_single(value: str, currency: str | None = "CNY") -> dict:
    return {
        "mode": "single",
        "value": value,
        "currency": currency,
        "is_estimate": True,
        "input_unit": "ten_thousand",
        "source_text": f"{value} 元",
    }


def amount_range(minimum: str, maximum: str) -> dict:
    return {
        "mode": "range",
        "min_value": minimum,
        "max_value": maximum,
        "currency": "CNY",
        "is_estimate": True,
        "input_unit": "ten_thousand",
        "source_text": f"{minimum}-{maximum} 元",
    }


def close_month(year: int) -> dict:
    return {
        "start": f"{year}-01-01",
        "end": f"{year}-01-31",
        "precision": "month",
        "source_text": f"{year} 年 1 月",
        "anchor_date": "2026-12-05",
    }


def validation_messages(exc: ValueError) -> list[str]:
    if hasattr(exc, "errors"):
        return [
            error.get("msg", str(exc))
            for error in exc.errors()
        ]
    return [str(exc)]


def case(
    case_id: str,
    *,
    customer_name: str | None,
    contact_name: str | None = None,
    stage: str | None = "needs_confirmed",
    amount: dict | None = None,
    close: dict | None = None,
    task: bool = True,
    include_evidence: bool = True,
    customer_candidates: int = 1,
    opportunity_candidates: int = 0,
) -> dict:
    ev = evidence() if include_evidence else None
    raw = {
        "customer_name": customer_name,
        "customer_evidence": ev,
        "contact_name": contact_name,
        "contact_evidence": ev if contact_name else None,
        "stage_code": stage,
        "stage_evidence": ev if stage else None,
        "amount": amount,
        "amount_evidence": ev if amount else None,
        "expected_close": close,
        "close_evidence": ev if close else None,
        "tasks": (
            [
                {
                    "title": "安排下一步沟通",
                    "due_at": "2026-12-20T10:00:00+08:00",
                    "priority": "normal",
                    "evidence": ev,
                }
            ]
            if task
            else []
        ),
        "summary": "客户确认需求，进入下一阶段。",
        "warnings": [],
    }
    fields = []
    expected_evidence = {}
    if customer_name:
        errors = [] if include_evidence else ["缺少证据"]
        if customer_candidates == 0:
            errors.append("未匹配到客户")
        elif customer_candidates > 1:
            errors.append("客户名称匹配到多个候选")
        fields.append(
            {
                "key": "customer.customer_name",
                "new_value": customer_name,
                "validation_errors": errors,
            }
        )
        if include_evidence:
            expected_evidence["customer.customer_name"] = {
                "locator_type": "page",
                "page_no": 1,
            }
    if contact_name:
        fields.append(
            {
                "key": "contact.contact_name",
                "new_value": contact_name,
                "validation_errors": [] if include_evidence else ["缺少证据"],
            }
        )
        if include_evidence:
            expected_evidence["contact.contact_name"] = {
                "locator_type": "page",
                "page_no": 1,
            }
    if stage:
        errors = [] if include_evidence else ["缺少证据"]
        fields.append(
            {
                "key": "stage.stage_code",
                "new_value": stage,
                "validation_errors": errors,
            }
        )
        if include_evidence:
            expected_evidence["stage.stage_code"] = {
                "locator_type": "page",
                "page_no": 1,
            }
    if amount is not None:
        mode = amount.get("mode")
        evidence_errors = [] if include_evidence else ["缺少证据"]
        if mode in ("single", "range") and not amount.get("currency"):
            new_value = None
            errors = evidence_errors + ["金额缺少币种"]
        elif mode == "unknown" and any(
            amount.get(key) is not None
            for key in ("value", "min_value", "max_value", "currency", "is_estimate")
        ):
            new_value = None
            errors = evidence_errors + ["金额缺少币种或模式不明确，请人工确认"]
        else:
            try:
                group = AmountGroup(
                    mode=mode,
                    value=amount.get("value"),
                    min_value=amount.get("min_value"),
                    max_value=amount.get("max_value"),
                    currency=amount.get("currency"),
                    is_estimate=amount.get("is_estimate"),
                    input_unit=amount.get("input_unit"),
                    source_text=amount.get("source_text"),
                )
                new_value = group.to_snapshot()
                errors = evidence_errors
            except ValueError as exc:
                new_value = None
                errors = evidence_errors + validation_messages(exc)
        fields.append(
            {
                "key": "amount.amount_group",
                "new_value": new_value,
                "validation_errors": errors,
            }
        )
        if include_evidence:
            expected_evidence["amount.amount_group"] = {
                "locator_type": "page",
                "page_no": 1,
            }
    if close is not None:
        evidence_errors = [] if include_evidence else ["缺少证据"]
        if (
            close.get("precision") != "unknown"
            and close.get("anchor_date") is None
            and close.get("source_text")
            and any(
                word in close["source_text"]
                for word in ("明年", "今年", "后年", "上半年", "下半年")
            )
        ):
            new_value = None
            errors = evidence_errors + ["相对时间缺少锚点日期"]
        else:
            try:
                group = ExpectedCloseGroup(
                    start=close.get("start"),
                    end=close.get("end"),
                    precision=close.get("precision"),
                    source_text=close.get("source_text"),
                    anchor_date=close.get("anchor_date"),
                )
                new_value = group.to_snapshot()
                errors = evidence_errors
            except ValueError as exc:
                new_value = None
                errors = evidence_errors + validation_messages(exc)
        fields.append(
            {
                "key": "expected_close.expected_close_group",
                "new_value": new_value,
                "validation_errors": errors,
            }
        )
        if include_evidence:
            expected_evidence["expected_close.expected_close_group"] = {
                "locator_type": "page",
                "page_no": 1,
            }
    return {
        "case_id": case_id,
        "fixture_version": 1,
        "input": {
            "customer": {"id": CUSTOMER_ID, "name": customer_name or "未命名客户"},
            "visit": {
                "id": "00000000-0000-0000-0000-000000000001",
                "visit_at": "2026-12-05T10:00:00+08:00",
                "primary_contact_name": None,
            },
            "attachments": [
                {
                    "id": ATTACHMENT_ID,
                    "filename": "notes.pdf",
                    "pages": [{"page_no": 1, "text": "客户确认需求。"}],
                    "blocks": [],
                }
            ],
            "pages": [
                {
                    "attachment_id": ATTACHMENT_ID,
                    "page_no": 1,
                    "text": "客户确认需求。",
                }
            ],
            "blocks": [],
            "context_truncated": False,
        },
        "raw_output": raw,
        "expected": {
            "fields": fields,
            "evidence": expected_evidence,
            "task_count": 1 if task else 0,
            "customer_candidates": customer_candidates,
            "opportunity_candidates": opportunity_candidates,
        },
    }


def build_cases() -> list[dict]:
    cases: list[dict] = []
    names = ["星海科技", "远山制造", "云帆能源"]
    for index, name in enumerate(names, start=1):
        year = 2026 + index
        cases.append(
            case(
                f"gold_single_{index:02d}",
                customer_name=name,
                contact_name="王总",
                amount=amount_single(f"{800000 * index}"),
                close=close_month(year),
            )
        )
        cases.append(
            case(
                f"gold_missing_currency_{index:02d}",
                customer_name=name,
                amount=amount_single(f"{700000 * index}", currency=None),
                close=close_month(year),
            )
        )
        cases.append(
            case(
                f"gold_range_{index:02d}",
                customer_name=name,
                amount=amount_range(f"{800000 * index}", f"{1000000 * index}"),
                close={
                    "start": f"{year}-01-01",
                    "end": f"{year}-03-31",
                    "precision": "quarter",
                    "source_text": f"{year} 年一季度",
                    "anchor_date": "2026-12-05",
                },
            )
        )
        cases.append(
            case(
                f"gold_relative_close_{index:02d}",
                customer_name=name,
                close={
                    "start": f"{year}-01-01",
                    "end": f"{year}-06-30",
                    "precision": "half_year",
                    "source_text": "明年上半年",
                    "anchor_date": None,
                },
            )
        )
        cases.append(
            case(
                f"gold_unknown_amount_{index:02d}",
                customer_name=name,
                amount={
                    "mode": "unknown",
                    "value": str(800000 * index),
                    "currency": None,
                    "is_estimate": True,
                    "source_text": "预算约 80 万",
                },
            )
        )
        cases.append(
            case(
                f"gold_missing_evidence_{index:02d}",
                customer_name=name,
                include_evidence=False,
            )
        )
        cases.append(
            case(
                f"gold_customer_ambiguous_{index:02d}",
                customer_name=name,
                customer_candidates=2,
            )
        )
        cases.append(
            case(
                f"gold_bad_range_{index:02d}",
                customer_name=name,
                amount=amount_range(f"{1000000 * index}", f"{800000 * index}"),
            )
        )
        cases.append(
            case(
                f"gold_exact_close_{index:02d}",
                customer_name=name,
                close={
                    "start": f"{year}-06-30",
                    "end": f"{year}-06-30",
                    "precision": "exact_day",
                    "source_text": f"{year}-06-30",
                    "anchor_date": "2026-12-05",
                },
            )
        )
        cases.append(
            case(
                f"gold_task_only_{index:02d}",
                customer_name=None,
                stage=None,
                task=True,
            )
        )
        cases.append(
            case(
                f"gold_no_customer_match_{index:02d}",
                customer_name=name,
                customer_candidates=0,
                stage=None,
                task=False,
            )
        )
        cases.append(
            case(
                f"gold_multi_opportunity_{index:02d}",
                customer_name=name,
                opportunity_candidates=2,
                task=False,
            )
        )
        cases.append(
            case(
                f"gold_contact_only_{index:02d}",
                customer_name=None,
                contact_name="王总",
                stage=None,
                task=False,
            )
        )
        cases.append(
            case(
                f"gold_unknown_without_value_{index:02d}",
                customer_name=name,
                amount={
                    "mode": "unknown",
                    "value": None,
                    "min_value": None,
                    "max_value": None,
                    "currency": None,
                    "is_estimate": None,
                    "source_text": "预算待确认",
                },
                task=False,
            )
        )
    return cases


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    for item in build_cases():
        path = ROOT / f"{item['case_id']}.json"
        path.write_text(
            json.dumps(item, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print(f"wrote {len(list(ROOT.glob('*.json')))} fixtures to {ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
