"""Real OCR smoke test: render Chinese text to an image and run RapidOCR."""

import tempfile
from pathlib import Path

import pymupdf

from app.parsers.ocr import ocr_image


def main() -> int:
    document = pymupdf.open()
    page = document.new_page()
    font_path = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
    page.insert_text(
        (72, 96),
        "客户预算八十万，计划明年上半年签约。",
        fontsize=18,
        fontfile=font_path,
        fontname="wqy",
    )
    pixmap = page.get_pixmap(dpi=200)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "ocr-smoke.png"
        pixmap.save(str(path))
        text = ocr_image(path, timeout_seconds=60)
    print("ocr_chars", len(text))
    print("ocr_text", text.replace("\n", " | ")[:300])
    return 0 if text.strip() else 1


if __name__ == "__main__":
    raise SystemExit(main())
