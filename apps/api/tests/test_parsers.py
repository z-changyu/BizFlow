from pathlib import Path

import docx
import pymupdf
import pypdf
from PIL import Image

from app.parsers import parse_file
from app.parsers.pdf import parse_pdf


def test_text_parser(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("客户预算约 80 万\n明年上半年启动一期项目", encoding="utf-8")

    output = parse_file(path, path.name)

    assert output.status == "succeeded"
    assert output.parser_type == "text"
    assert output.pages[0].text.startswith("客户预算")
    assert output.report["coverage"] == 1.0


def test_docx_parser_extracts_paragraphs_and_table_cells(tmp_path: Path) -> None:
    document = docx.Document()
    document.add_paragraph("客户需求：一期数字化项目")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "预算"
    table.cell(0, 1).text = "80 万"
    path = tmp_path / "notes.docx"
    document.save(path)

    output = parse_file(path, path.name)

    assert output.status == "succeeded"
    assert output.parser_type == "docx"
    assert any(block.block_type == "paragraph" for block in output.blocks)
    assert any(
        block.block_type == "table_cell" and block.text == "80 万"
        for block in output.blocks
    )
    assert output.report["block_count"] == len(output.blocks)


def test_docx_with_embedded_image_is_partial(tmp_path: Path) -> None:
    image_path = tmp_path / "inline.png"
    Image.new("RGB", (16, 16), "white").save(image_path)
    document = docx.Document()
    document.add_paragraph("客户现场照片见下")
    document.add_picture(str(image_path))
    path = tmp_path / "with-image.docx"
    document.save(path)

    output = parse_file(path, path.name)

    assert output.status == "partial"
    assert output.report["docx_image_count"] == 1
    assert any("内嵌图片" in warning for warning in output.report["warnings"])


def test_text_pdf_parser(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Customer needs a product demo in the first half of next year. "
        "Budget is about 800000 CNY.",
    )
    path = tmp_path / "notes.pdf"
    document.save(str(path))
    document.close()

    output = parse_file(path, path.name)

    assert output.status == "succeeded"
    assert output.parser_type == "pdf_text"
    assert "800000" in output.pages[0].text
    assert output.report["coverage"] == 1.0


def test_pdf_page_limit_is_partial(tmp_path: Path) -> None:
    document = pymupdf.open()
    for index in range(3):
        page = document.new_page()
        page.insert_text((72, 72), f"page {index + 1} enough text " * 3)
    path = tmp_path / "many.pdf"
    document.save(str(path))
    document.close()

    output = parse_pdf(path, min_chars=10, max_pages=1)

    assert output.status == "partial"
    assert len(output.pages) == 1
    assert output.report["total_pages"] == 3
    assert any("页数超过限制" in warning for warning in output.report["warnings"])


def test_encrypted_pdf_fails(tmp_path: Path) -> None:
    plain = tmp_path / "plain.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "secret content that should not be parsed")
    document.save(str(plain))
    document.close()

    reader = pypdf.PdfReader(str(plain))
    writer = pypdf.PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt("user-pass", "owner-pass", algorithm="RC4-128")
    encrypted = tmp_path / "encrypted.pdf"
    with encrypted.open("wb") as handle:
        writer.write(handle)

    output = parse_file(encrypted, encrypted.name)

    assert output.status == "failed"
    assert output.report["error_code"] == "encrypted_pdf"


def test_corrupt_pdf_fails(tmp_path: Path) -> None:
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"not a real pdf")

    output = parse_file(path, path.name)

    assert output.status == "failed"
    assert output.report["error_code"] in {"pdf_read_failed", "parser_error"}
