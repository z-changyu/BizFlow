"""DOCX parser: paragraphs and table cells, plus embedded image detection."""

from pathlib import Path

import docx

from app.parsers.base import ParsedBlock, ParseOutput, build_report

PARSER_TYPE = "docx"
PARSER_VERSION = "1"


def parse_docx(path: Path) -> ParseOutput:
    try:
        document = docx.Document(str(path))
    except Exception as exc:  # noqa: BLE001
        return ParseOutput(
            status="failed",
            parser_type=PARSER_TYPE,
            report=build_report(
                parser_type=PARSER_TYPE,
                parser_version=PARSER_VERSION,
                error_code="docx_open_failed",
                error_message=str(exc),
            ),
        )

    blocks: list[ParsedBlock] = []
    block_no = 0

    for paragraph_index, paragraph in enumerate(document.paragraphs):
        text = paragraph.text.strip()
        if not text:
            continue
        blocks.append(
            ParsedBlock(
                block_no=block_no,
                block_type="paragraph",
                paragraph_index=paragraph_index,
                text=text,
            )
        )
        block_no += 1

    for table_index, table in enumerate(document.tables):
        for row_index, row in enumerate(table.rows):
            for column_index, cell in enumerate(row.cells):
                text = cell.text.strip()
                if not text:
                    continue
                blocks.append(
                    ParsedBlock(
                        block_no=block_no,
                        block_type="table_cell",
                        table_index=table_index,
                        row_index=row_index,
                        column_index=column_index,
                        text=text,
                    )
                )
                block_no += 1

    image_count = len(document.inline_shapes)
    warnings: list[str] = []
    if image_count:
        warnings.append(
            f"检测到 {image_count} 张内嵌图片，MVP 不解析图片文字，请单独上传图片"
        )

    if not blocks:
        return ParseOutput(
            status="failed" if not image_count else "partial",
            parser_type=PARSER_TYPE,
            blocks=[],
            report=build_report(
                parser_type=PARSER_TYPE,
                parser_version=PARSER_VERSION,
                docx_image_count=image_count,
                block_count=0,
                coverage=0.0,
                error_code="empty_text" if not image_count else None,
                error_message="DOCX 没有可用文本" if not image_count else None,
                warnings=warnings,
            ),
        )

    status = "partial" if image_count else "succeeded"
    return ParseOutput(
        status=status,
        parser_type=PARSER_TYPE,
        blocks=blocks,
        report=build_report(
            parser_type=PARSER_TYPE,
            parser_version=PARSER_VERSION,
            docx_image_count=image_count,
            block_count=len(blocks),
            coverage=1.0,
            warnings=warnings,
        ),
    )
