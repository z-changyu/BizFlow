"""Deterministic validation and diff construction for agent suggestions."""

import re
from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from app.agent.schemas import (
    DiffField,
    DiffResult,
    Evidence,
    ExtractionResult,
    RawAmount,
    RawClose,
)
from app.domain.amount import AmountGroup, AmountMode
from app.domain.close_date import ClosePrecision, ExpectedCloseGroup
from app.models import Opportunity
from app.services.opportunity_write import amount_snapshot, close_snapshot

RELATIVE_CLOSE_PATTERN = re.compile(
    r"明年|今年|后年|去年|本年|本季度|下季度|上季度|"
    r"上半年|下半年|本月|下个月|本周|下周|月底|年底|年中|季度末|年末"
)


def normalize_amount(raw: RawAmount | None) -> tuple[dict[str, Any] | None, list[str]]:
    if raw is None:
        return None, []
    mode = raw.mode
    if mode is None:
        if raw.min_value is not None or raw.max_value is not None:
            mode = "range"
        elif raw.value is not None:
            mode = "single"
        else:
            mode = "unknown"
    if mode == "unknown":
        if any(
            item is not None
            for item in (
                raw.value,
                raw.min_value,
                raw.max_value,
                raw.currency,
                raw.is_estimate,
            )
        ):
            return None, ["金额缺少币种或模式不明确，请人工确认"]
        return (
            AmountGroup(
                mode=AmountMode.UNKNOWN,
                input_unit=raw.input_unit,
                source_text=raw.source_text,
            ).to_snapshot(),
            [],
        )
    if mode in ("single", "range") and not raw.currency:
        return None, ["金额缺少币种"]
    if mode in ("single", "range") and raw.is_estimate is None:
        return None, ["金额缺少是否估算标记"]
    try:
        group = AmountGroup(
            mode=AmountMode(mode),
            value=raw.value,
            min_value=raw.min_value,
            max_value=raw.max_value,
            currency=raw.currency,
            is_estimate=raw.is_estimate,
            input_unit=raw.input_unit,
            source_text=raw.source_text,
        )
        return group.to_snapshot(), []
    except ValidationError as exc:
        return None, [_format_error(err) for err in exc.errors()]


def normalize_close(raw: RawClose | None) -> tuple[dict[str, Any] | None, list[str]]:
    if raw is None:
        return None, []
    precision = raw.precision
    if precision is None:
        if raw.start is None and raw.end is None:
            precision = "unknown"
        else:
            return None, ["缺少预计签约精度"]
    if (
        precision != "unknown"
        and raw.anchor_date is None
        and raw.source_text
        and RELATIVE_CLOSE_PATTERN.search(raw.source_text)
    ):
        return None, ["相对时间缺少锚点日期"]
    try:
        group = ExpectedCloseGroup(
            start=raw.start,
            end=raw.end,
            precision=ClosePrecision(precision),
            source_text=raw.source_text,
            anchor_date=raw.anchor_date,
        )
        return group.to_snapshot(), []
    except ValidationError as exc:
        return None, [_format_error(err) for err in exc.errors()]


def _format_error(error: Mapping[str, Any]) -> str:
    location = ".".join(str(item) for item in error.get("loc", []))
    message = error.get("msg", "校验失败")
    return f"{location}: {message}" if location else str(message)


def evidence_errors(evidence: Evidence | None, context: dict[str, Any]) -> list[str]:
    if evidence is None:
        return ["缺少证据"]
    if evidence.attachment_id is None:
        return ["缺少证据附件"]
    attachment_id = str(evidence.attachment_id)
    attachment_ids = {item["id"] for item in context.get("attachments", [])}
    if attachment_id not in attachment_ids:
        return ["证据附件不属于本次拜访"]
    if evidence.locator_type is None:
        return ["缺少证据定位类型"]
    if not (evidence.source_text or "").strip():
        return ["缺少证据原文"]

    locator = evidence.locator or {}
    pages = context.get("pages", [])
    blocks = context.get("blocks", [])

    if evidence.locator_type == "page":
        page_no = locator.get("page_no")
        if not any(
            page["attachment_id"] == attachment_id and page["page_no"] == page_no
            for page in pages
        ):
            return ["证据页不存在"]
    elif evidence.locator_type == "paragraph":
        paragraph_index = locator.get("paragraph_index")
        if not any(
            block["attachment_id"] == attachment_id
            and block["block_type"] == "paragraph"
            and block["paragraph_index"] == paragraph_index
            for block in blocks
        ):
            return ["证据段落不存在"]
    elif evidence.locator_type == "table_cell":
        if not any(
            block["attachment_id"] == attachment_id
            and block["block_type"] == "table_cell"
            and block["table_index"] == locator.get("table_index")
            and block["row_index"] == locator.get("row_index")
            and block["column_index"] == locator.get("column_index")
            for block in blocks
        ):
            return ["证据表格单元不存在"]
    elif evidence.locator_type == "char_range":
        if not any(page["attachment_id"] == attachment_id for page in pages):
            return ["证据文本页不存在"]
    elif evidence.locator_type == "image_bbox":
        page_no = locator.get("page_no")
        bbox = locator.get("bbox")
        page_exists = any(
            page["attachment_id"] == attachment_id and page["page_no"] == page_no
            for page in pages
        )
        if (
            not page_exists
            or not isinstance(bbox, (list, tuple))
            or len(bbox) != 4
        ):
            return ["证据图片区域不存在"]
    return []


def _confidence(
    base: float,
    errors: list[str],
    ambiguity: bool = False,
    *,
    parse_penalty: float = 0.0,
    truncated: bool = False,
) -> float:
    """Heuristic review priority, not a calibrated probability.

    Beyond validation errors and entity ambiguity, the score is reduced when
    the underlying material is weak: OCR or partial parses, and runs whose
    context was truncated (the model may not have seen the cited passage).
    """
    score = base
    if errors:
        score -= 0.3
    if ambiguity:
        score -= 0.2
    if parse_penalty:
        score -= parse_penalty
    if truncated:
        score -= 0.1
    return round(max(0.0, min(0.99, score)), 3)


def _parse_penalty(context: dict[str, Any]) -> float:
    """Penalty for weak source material: partial parses and OCR pages."""
    attachments = context.get("attachments") or []
    penalty = 0.0
    if any(item.get("parse_status") == "partial" for item in attachments):
        penalty += 0.1
    pages = context.get("pages") or []
    if pages and all(page.get("ocr_used") for page in pages):
        penalty += 0.05
    return penalty


def _evidence_dict(evidence: Evidence | None) -> dict[str, Any] | None:
    return evidence.model_dump(mode="json") if evidence is not None else None


def build_diff(
    *,
    extraction: ExtractionResult,
    context: dict[str, Any],
    target_opportunity: Opportunity | None,
    customer_candidates: list[dict[str, Any]],
    opportunity_candidates: list[dict[str, Any]],
    confidence_policy_version: str,
) -> DiffResult:
    fields: list[DiffField] = []
    warnings = list(extraction.warnings)
    parse_penalty = _parse_penalty(context)
    truncated = bool(context.get("context_truncated"))

    if extraction.customer_name:
        errors = evidence_errors(extraction.customer_evidence, context)
        if len(customer_candidates) > 1:
            errors.append("客户名称匹配到多个候选")
        elif not customer_candidates:
            errors.append("未匹配到客户")
        fields.append(
            DiffField(
                field_group="customer",
                field="customer_name",
                old_value=context["customer"]["name"],
                new_value=extraction.customer_name,
                source_text=(
                    extraction.customer_evidence.source_text
                    if extraction.customer_evidence
                    else None
                ),
                evidence=extraction.customer_evidence,
                confidence=_confidence(
                    0.9,
                    errors,
                    len(customer_candidates) > 1,
                    parse_penalty=parse_penalty,
                    truncated=truncated,
                ),
                validation_errors=errors,
            )
        )

    if extraction.contact_name:
        evidence = extraction.contact_evidence
        errors = evidence_errors(evidence, context)
        fields.append(
            DiffField(
                field_group="contact",
                field="contact_name",
                old_value=context["visit"].get("primary_contact_name"),
                new_value=extraction.contact_name,
                source_text=evidence.source_text if evidence else None,
                evidence=evidence,
                confidence=_confidence(
                    0.8, errors, parse_penalty=parse_penalty, truncated=truncated
                ),
                validation_errors=errors,
            )
        )

    if extraction.stage_code:
        evidence = extraction.stage_evidence
        errors = evidence_errors(evidence, context)
        if target_opportunity is None:
            warnings.append("当前客户没有唯一商机，确认后将创建新商机")
        fields.append(
            DiffField(
                field_group="stage",
                field="stage_code",
                old_value=(
                    target_opportunity.stage_code if target_opportunity else None
                ),
                new_value=extraction.stage_code.value,
                source_text=evidence.source_text if evidence else None,
                evidence=evidence,
                confidence=_confidence(
                    0.85, errors, parse_penalty=parse_penalty, truncated=truncated
                ),
                validation_errors=errors,
            )
        )

    if extraction.amount is not None:
        evidence = extraction.amount_evidence
        new_value, errors = normalize_amount(extraction.amount)
        errors = evidence_errors(evidence, context) + errors
        fields.append(
            DiffField(
                field_group="amount",
                field="amount_group",
                old_value=(
                    amount_snapshot(target_opportunity)
                    if target_opportunity is not None
                    else None
                ),
                new_value=new_value,
                source_text=(
                    extraction.amount.source_text
                    or (evidence.source_text if evidence else None)
                ),
                evidence=evidence,
                confidence=_confidence(
                    0.9, errors, parse_penalty=parse_penalty, truncated=truncated
                ),
                validation_errors=errors,
            )
        )

    if extraction.expected_close is not None:
        evidence = extraction.close_evidence
        new_value, errors = normalize_close(extraction.expected_close)
        errors = evidence_errors(evidence, context) + errors
        fields.append(
            DiffField(
                field_group="expected_close",
                field="expected_close_group",
                old_value=(
                    close_snapshot(target_opportunity)
                    if target_opportunity is not None
                    else None
                ),
                new_value=new_value,
                source_text=(
                    extraction.expected_close.source_text
                    or (evidence.source_text if evidence else None)
                ),
                evidence=evidence,
                confidence=_confidence(
                    0.85, errors, parse_penalty=parse_penalty, truncated=truncated
                ),
                validation_errors=errors,
            )
        )

    if context.get("context_truncated"):
        warnings.append("附件文本超过上下文限制，已截断")

    return DiffResult(
        fields=fields,
        customer_candidates=customer_candidates,
        opportunity_candidates=opportunity_candidates,
        target_opportunity_id=(
            target_opportunity.id if target_opportunity is not None else None
        ),
        tasks=extraction.tasks,
        summary=extraction.summary,
        warnings=warnings,
        confidence_policy_version=confidence_policy_version,
    )
