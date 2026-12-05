"""TXT / Markdown parser."""

from pathlib import Path

from app.parsers.base import ParsedPage, ParseOutput, build_report

PARSER_TYPE = "text"
PARSER_VERSION = "1"


def parse_text(path: Path) -> ParseOutput:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = raw.decode("gb18030")
        except UnicodeDecodeError:
            return ParseOutput(
                status="failed",
                parser_type=PARSER_TYPE,
                report=build_report(
                    parser_type=PARSER_TYPE,
                    parser_version=PARSER_VERSION,
                    error_code="encoding_error",
                    error_message="文件不是 UTF-8 或 GB18030 文本",
                ),
            )

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE,
            report=build_report(
                parser_type=PARSER_TYPE,
                parser_version=PARSER_VERSION,
                error_code="empty_text",
                error_message="文件没有有效文本",
            ),
        )

    page = ParsedPage(page_no=1, text=normalized, ocr_used=False)
    return ParseOutput(
        status="succeeded",
        parser_type=PARSER_TYPE,
        pages=[page],
        report=build_report(
            parser_type=PARSER_TYPE,
            parser_version=PARSER_VERSION,
            total_pages=1,
            parsed_pages=1,
            coverage=1.0,
        ),
    )
