"""RapidOCR adapter. Imported lazily by PDF/image parsers."""

import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from pathlib import Path

import pymupdf
from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-untyped]

_lock = threading.Lock()
_engine: RapidOCR | None = None


def _get_engine() -> RapidOCR:
    global _engine
    if _engine is None:
        _engine = RapidOCR()
    return _engine


def _ocr_image_sync(path: str | Path) -> str:
    engine = _get_engine()
    with _lock:
        result, _elapse = engine(str(path))
    if not result:
        return ""
    lines = [
        str(item[1]).strip()
        for item in result
        if len(item) > 1 and str(item[1]).strip()
    ]
    return "\n".join(lines)


def ocr_image(
    path: str | Path, timeout_seconds: int | None = None
) -> str:
    if not timeout_seconds:
        return _ocr_image_sync(path)
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(_ocr_image_sync, path)
    try:
        return future.result(timeout=timeout_seconds)
    except FuturesTimeout as exc:
        raise TimeoutError(
            f"OCR 超过 {timeout_seconds} 秒，已跳过该页"
        ) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def ocr_pdf_pages(
    path: Path,
    page_numbers: list[int],
    timeout_seconds: int | None = None,
) -> dict[int, str]:
    document = pymupdf.open(str(path))
    output: dict[int, str] = {}
    try:
        for page_no in page_numbers:
            try:
                page = document.load_page(page_no - 1)
                pixmap = page.get_pixmap(dpi=200)
                with tempfile.NamedTemporaryFile(
                    suffix=".png", delete=False
                ) as temp:
                    temp.write(pixmap.tobytes("png"))
                    temp_path = Path(temp.name)
                try:
                    text = ocr_image(
                        temp_path, timeout_seconds=timeout_seconds
                    ).strip()
                finally:
                    temp_path.unlink(missing_ok=True)
                if text:
                    output[page_no] = text
            except Exception:  # noqa: BLE001
                continue
    finally:
        document.close()
    return output
