"""Image parser using RapidOCR."""

from pathlib import Path

from app.core.config import settings
from app.parsers.base import ParsedPage, ParseOutput, build_report

PARSER_TYPE = "image_ocr"
PARSER_VERSION = "1"


def parse_image(path: Path) -> ParseOutput:
    try:
        from app.parsers.ocr import ocr_image

        text = ocr_image(
            path, timeout_seconds=settings.ocr_page_timeout_seconds
        ).strip()
    except Exception as exc:  # noqa: BLE001
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE,
            report=build_report(
                parser_type=PARSER_TYPE,
                parser_version=PARSER_VERSION,
                error_code="ocr_failed",
                error_message=str(exc),
            ),
        )

    if not text:
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE,
            report=build_report(
                parser_type=PARSER_TYPE,
                parser_version=PARSER_VERSION,
                error_code="no_text",
                error_message="图片未识别到文字，请重新上传清晰图片或补充文字",
            ),
        )

    page = ParsedPage(page_no=1, text=text, ocr_used=True)
    return ParseOutput(
        status="succeeded",
        parser_type=PARSER_TYPE,
        pages=[page],
        report=build_report(
            parser_type=PARSER_TYPE,
            parser_version=PARSER_VERSION,
            total_pages=1,
            parsed_pages=1,
            ocr_pages=1,
            coverage=1.0,
        ),
    )
