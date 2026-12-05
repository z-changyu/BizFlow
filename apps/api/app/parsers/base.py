"""Shared parser result types and parse report builder."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol


@dataclass
class ParsedPage:
    page_no: int
    text: str
    ocr_used: bool = False
    parse_status: str = "succeeded"


@dataclass
class ParsedBlock:
    block_no: int
    block_type: str
    text: str
    paragraph_index: int | None = None
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None


@dataclass
class ParseOutput:
    status: str
    parser_type: str
    pages: list[ParsedPage] = field(default_factory=list)
    blocks: list[ParsedBlock] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


class DocumentParser(Protocol):
    parser_type: str

    def parse(self, path) -> ParseOutput: ...


def build_report(
    *,
    parser_type: str,
    parser_version: str,
    total_pages: int | None = None,
    parsed_pages: int = 0,
    ocr_pages: int = 0,
    low_text_pages: list[int] | None = None,
    failed_pages: list[int] | None = None,
    docx_image_count: int = 0,
    block_count: int | None = None,
    coverage: float | None = None,
    error_code: str | None = None,
    error_message: str | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "parser_type": parser_type,
        "parser_version": parser_version,
        "total_pages": total_pages,
        "parsed_pages": parsed_pages,
        "ocr_pages": ocr_pages,
        "low_text_pages": low_text_pages or [],
        "failed_pages": failed_pages or [],
        "docx_image_count": docx_image_count,
        "block_count": block_count,
        "coverage": coverage,
        "error_code": error_code,
        "error_message": error_message,
        "warnings": warnings or [],
        "completed_at": datetime.now(UTC).isoformat(),
    }
