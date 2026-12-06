"""PDF parser: text pages first, OCR fallback for low-text pages."""

from pathlib import Path

import pypdf

from app.core.config import settings
from app.parsers.base import ParsedPage, ParseOutput, build_report

PARSER_TYPE_TEXT = "pdf_text"
PARSER_TYPE_OCR = "pdf_ocr"
PARSER_VERSION = "1"


class EncryptedPdfError(Exception):
    pass


def _extract_pages(path: Path, max_pages: int | None = None) -> tuple[list[tuple[int, str]], int]:
    reader = pypdf.PdfReader(str(path))
    if reader.is_encrypted:
        raise EncryptedPdfError("PDF 已加密，无法解析")
    total = len(reader.pages)
    limit = min(total, max_pages) if max_pages is not None else total
    pages: list[tuple[int, str]] = []
    for index in range(limit):
        page = reader.pages[index]
        try:
            text = (page.extract_text() or "").strip()
        except Exception:  # noqa: BLE001
            text = ""
        pages.append((index + 1, text))
    return pages, total


def _page_status(text: str, min_chars: int) -> str:
    if not text:
        return "failed"
    if len(text) < min_chars:
        return "partial"
    return "succeeded"


def parse_pdf(
    path: Path, *, min_chars: int = 40, max_pages: int | None = None
) -> ParseOutput:
    try:
        pages, total_pages = _extract_pages(path, max_pages)
    except EncryptedPdfError as exc:
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE_TEXT,
            report=build_report(
                parser_type=PARSER_TYPE_TEXT,
                parser_version=PARSER_VERSION,
                error_code="encrypted_pdf",
                error_message=str(exc),
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE_TEXT,
            report=build_report(
                parser_type=PARSER_TYPE_TEXT,
                parser_version=PARSER_VERSION,
                error_code="pdf_read_failed",
                error_message=str(exc),
            ),
        )

    if not pages:
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE_TEXT,
            report=build_report(
                parser_type=PARSER_TYPE_TEXT,
                parser_version=PARSER_VERSION,
                error_code="empty_pdf",
                error_message="PDF 没有页面",
            ),
        )

    total = total_pages
    parsed = [
        ParsedPage(
            page_no=page_no,
            text=text,
            ocr_used=False,
            parse_status=_page_status(text, min_chars),
        )
        for page_no, text in pages
    ]
    low_pages = [page.page_no for page in parsed if len(page.text) < min_chars]
    truncated = total > len(parsed)

    ocr_error: str | None = None
    if low_pages:
        try:
            from app.parsers.ocr import ocr_pdf_pages

            ocr_results = ocr_pdf_pages(
                path,
                low_pages,
                timeout_seconds=settings.ocr_page_timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            ocr_results = {}
            ocr_error = str(exc)

        for page in parsed:
            ocr_text = ocr_results.get(page.page_no, "").strip()
            if ocr_text:
                page.text = ocr_text
                page.ocr_used = True
                page.parse_status = "succeeded"

    failed_pages = [page.page_no for page in parsed if not page.text]
    remaining_low = [
        page.page_no for page in parsed if page.text and len(page.text) < min_chars
    ]
    parsed_pages = sum(1 for page in parsed if page.text)
    ocr_pages = sum(1 for page in parsed if page.ocr_used)
    coverage = parsed_pages / total

    warnings: list[str] = []
    if truncated:
        warnings.append(
            f"PDF 页数超过限制，仅解析前 {len(parsed)} 页（共 {total} 页）"
        )
    if ocr_error:
        warnings.append(f"OCR 未执行：{ocr_error}")
    if remaining_low:
        warnings.append("部分页面文本不足，建议人工核对")
    if failed_pages:
        warnings.append("部分页面没有有效文本")

    if parsed_pages == 0:
        status = "failed"
    elif truncated or failed_pages or remaining_low:
        status = "partial"
    else:
        status = "succeeded"

    parser_type = PARSER_TYPE_OCR if ocr_pages else PARSER_TYPE_TEXT
    return ParseOutput(
        status=status,
        parser_type=parser_type,
        pages=parsed,
        report=build_report(
            parser_type=parser_type,
            parser_version=PARSER_VERSION,
            total_pages=total,
            parsed_pages=parsed_pages,
            ocr_pages=ocr_pages,
            low_text_pages=remaining_low,
            failed_pages=failed_pages,
            coverage=coverage,
            error_code="no_text" if status == "failed" else None,
            error_message="PDF 没有可用文本" if status == "failed" else None,
            warnings=warnings,
        ),
    )
