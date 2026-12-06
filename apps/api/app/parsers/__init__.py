"""Parser dispatch by file extension."""

from pathlib import Path

from app.core.config import settings
from app.parsers.base import ParseOutput, build_report
from app.parsers.docx import parse_docx
from app.parsers.image import parse_image
from app.parsers.pdf import parse_pdf
from app.parsers.text import parse_text

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".txt", ".md"}
PARSER_VERSION = "1"


def parser_type_for(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    if suffix == ".docx":
        return "docx"
    if suffix in {".png", ".jpg", ".jpeg"}:
        return "image_ocr"
    if suffix in {".txt", ".md"}:
        return "text"
    return "unknown"


def parse_file(path: Path, filename: str) -> ParseOutput:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".pdf":
            return parse_pdf(
                path,
                min_chars=settings.pdf_text_min_chars_per_page,
                max_pages=settings.pdf_max_pages,
            )
        if suffix == ".docx":
            return parse_docx(path)
        if suffix in {".png", ".jpg", ".jpeg"}:
            return parse_image(path)
        if suffix in {".txt", ".md"}:
            return parse_text(path)
        return ParseOutput(
            status="failed",
            parser_type="unknown",
            report=build_report(
                parser_type="unknown",
                parser_version=PARSER_VERSION,
                error_code="unsupported_type",
                error_message=f"不支持的文件类型：{suffix or '未知'}",
            ),
        )
    except Exception as exc:  # noqa: BLE001
        return ParseOutput(
            status="failed",
            parser_type=parser_type_for(filename),
            report=build_report(
                parser_type=parser_type_for(filename),
                parser_version=PARSER_VERSION,
                error_code="parser_error",
                error_message=str(exc),
            ),
        )
