from __future__ import annotations

import importlib.metadata
import os
import shutil
import subprocess
import time
from typing import Any

from PIL import Image

from app.core.config import get_settings

from ..contracts import (
    OCRDocumentResult,
    OCRErrorCode,
    OCRPageResult,
    OCRPageStatus,
    OCRProviderError,
    OCRTextBlock,
    aggregate_document_status,
)
from ..preprocessing import PreprocessedDocument, PreprocessedPage


def _resolve_tesseract_bin() -> str | None:
    configured = get_settings().tesseract_cmd.strip()
    if configured and os.path.exists(configured):
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(candidate):
            return candidate
    return None


class TesseractOCRProvider:
    engine_name = "tesseract"

    def __init__(self, *, psm: int = 6, oem: int = 3) -> None:
        self.psm = psm
        self.oem = oem

    def is_available(self) -> bool:
        try:
            import pytesseract  # noqa: F401
        except ImportError:
            return False
        return _resolve_tesseract_bin() is not None

    def get_versions(self) -> tuple[str, str | None]:
        try:
            wrapper_ver = importlib.metadata.version("pytesseract")
        except importlib.metadata.PackageNotFoundError:
            wrapper_ver = "not_installed"
        bin_path = _resolve_tesseract_bin()
        if not bin_path:
            return wrapper_ver, None
        try:
            out = subprocess.check_output([bin_path, "--version"], text=True, stderr=subprocess.STDOUT, timeout=5)
            first_line = out.splitlines()[0].strip() if out else "unknown"
            return wrapper_ver, first_line
        except Exception:
            return wrapper_ver, "unknown"

    def _ensure_ready(self, language: str) -> tuple[Any, str]:
        try:
            import pytesseract
        except ImportError as exc:
            raise OCRProviderError(
                "ENGINE_NOT_INSTALLED",
                "pytesseract package is not installed",
                retryable=False,
            ) from exc

        bin_path = _resolve_tesseract_bin()
        if not bin_path:
            raise OCRProviderError(
                "ENGINE_NOT_INSTALLED",
                "Tesseract OCR executable is not installed on this system",
                retryable=False,
            )
        pytesseract.pytesseract.tesseract_cmd = bin_path

        lang = "eng" if language.lower() in {"en", "eng"} else language.lower()
        try:
            langs = set(pytesseract.get_languages(config=""))
            if langs and lang not in langs:
                raise OCRProviderError(
                    "UNSUPPORTED_LANGUAGE",
                    f"Tesseract language pack '{lang}' is not installed",
                    retryable=False,
                )
        except OCRProviderError:
            raise
        except Exception:
            pass
        return pytesseract, lang

    def _process_page(
        self,
        pytesseract: Any,
        lang: str,
        page: PreprocessedPage,
        *,
        page_timeout_seconds: float,
    ) -> OCRPageResult:
        t0 = time.perf_counter()
        if page.status == "failed":
            return OCRPageResult(
                page_number=page.page_number,
                blocks=[],
                full_text="",
                mean_confidence=None,
                processing_time_ms=0,
                status="failed",
                error_code="PAGE_RENDER_FAILED",
                error_message=page.error_message or "Page preprocessing failed",
            )
        if page.source_type == "pdf_text" and page.extracted_text_layer and page.image_path is None:
            lines = [ln.strip() for ln in page.extracted_text_layer.splitlines() if ln.strip()]
            blocks = [
                OCRTextBlock(
                    text=ln,
                    confidence=None,
                    bounding_box=[0, 0, page.width, page.height],
                    page_number=page.page_number,
                    reading_order=idx,
                    block_type="line",
                    metadata={"source": "pdf_text_layer"},
                )
                for idx, ln in enumerate(lines)
            ]
            return OCRPageResult(
                page_number=page.page_number,
                blocks=blocks,
                full_text="\n".join(lines),
                mean_confidence=None,
                processing_time_ms=int((time.perf_counter() - t0) * 1000),
                status="completed" if blocks else "empty",
            )

        if page.image_path is None or not page.image_path.exists():
            return OCRPageResult(
                page_number=page.page_number,
                blocks=[],
                full_text="",
                mean_confidence=None,
                processing_time_ms=0,
                status="failed",
                error_code="PAGE_RENDER_FAILED",
                error_message="Preprocessed page image missing",
            )

        config_str = f"--oem {self.oem} --psm {self.psm}"
        try:
            with Image.open(page.image_path) as img:
                data = pytesseract.image_to_data(
                    img,
                    lang=lang,
                    config=config_str,
                    output_type=pytesseract.Output.DICT,
                    timeout=page_timeout_seconds,
                )
        except RuntimeError as exc:
            msg = str(exc).lower()
            code: OCRErrorCode = "OCR_TIMEOUT" if "timeout" in msg else "OCR_PROVIDER_ERROR"
            return OCRPageResult(
                page_number=page.page_number,
                blocks=[],
                full_text="",
                mean_confidence=None,
                processing_time_ms=int((time.perf_counter() - t0) * 1000),
                status="failed",
                error_code=code,
                error_message="Tesseract inference timed out" if code == "OCR_TIMEOUT" else "Tesseract inference error",
            )
        except Exception:
            return OCRPageResult(
                page_number=page.page_number,
                blocks=[],
                full_text="",
                mean_confidence=None,
                processing_time_ms=int((time.perf_counter() - t0) * 1000),
                status="failed",
                error_code="OCR_PROVIDER_ERROR",
                error_message="Tesseract page inference error",
            )

        # Group recognized words by (block_num, par_num, line_num) preserving reading order.
        line_groups: dict[tuple[int, int, int], list[tuple[str, float | None, list[int]]]] = {}
        n = len(data.get("text", []))
        for i in range(n):
            txt = str(data["text"][i]).strip()
            if not txt:
                continue
            raw_conf = data["conf"][i]
            try:
                c_val = float(raw_conf)
                conf = round(c_val / 100.0, 4) if c_val >= 0 else None
            except (TypeError, ValueError):
                conf = None
            x = int(data["left"][i])
            y = int(data["top"][i])
            w = int(data["width"][i])
            h = int(data["height"][i])
            key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            line_groups.setdefault(key, []).append((txt, conf, [x, y, x + w, y + h]))

        parsed_blocks: list[OCRTextBlock] = []
        all_confs: list[float] = []
        lines_out: list[str] = []
        for idx, (_key, words) in enumerate(line_groups.items()):
            line_text = " ".join(w[0] for w in words)
            word_confs = [w[1] for w in words if w[1] is not None]
            line_conf = round(sum(word_confs) / len(word_confs), 4) if word_confs else None
            if line_conf is not None:
                all_confs.append(line_conf)
            x1 = min(w[2][0] for w in words)
            y1 = min(w[2][1] for w in words)
            x2 = max(w[2][2] for w in words)
            y2 = max(w[2][3] for w in words)
            lines_out.append(line_text)
            parsed_blocks.append(
                OCRTextBlock(
                    text=line_text,
                    confidence=line_conf,
                    bounding_box=[x1, y1, x2, y2],
                    page_number=page.page_number,
                    reading_order=idx,
                    block_type="line",
                    metadata={"psm": self.psm, "oem": self.oem},
                )
            )

        mean_conf = round(sum(all_confs) / len(all_confs), 4) if all_confs else None
        status: OCRPageStatus = (
            "empty"
            if not parsed_blocks
            else ("requires_review" if page.quality.quality_status == "poor" else "completed")
        )
        return OCRPageResult(
            page_number=page.page_number,
            blocks=parsed_blocks,
            full_text="\n".join(lines_out),
            mean_confidence=mean_conf,
            processing_time_ms=int((time.perf_counter() - t0) * 1000),
            status=status,
        )

    def process_document(
        self,
        doc: PreprocessedDocument,
        *,
        language: str = "en",
        page_timeout_seconds: float = 30.0,
    ) -> OCRDocumentResult:
        t0 = time.perf_counter()
        pytesseract, lang = self._ensure_ready(language)
        engine_ver, model_ver = self.get_versions()
        page_results = [
            self._process_page(pytesseract, lang, page, page_timeout_seconds=page_timeout_seconds)
            for page in doc.pages
        ]
        profile = doc.pages[0].preprocessing_profile if doc.pages else "original"
        return OCRDocumentResult(
            document_id=doc.document_id,
            engine_name=self.engine_name,
            engine_version=engine_ver,
            model_version=model_ver,
            preprocessing_profile=profile,
            pages=page_results,
            status=aggregate_document_status(page_results),
            total_processing_time_ms=int((time.perf_counter() - t0) * 1000),
        )
