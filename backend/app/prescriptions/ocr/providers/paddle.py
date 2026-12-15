from __future__ import annotations

import importlib.metadata
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from typing import Any

from ..contracts import (
    OCRDocumentResult,
    OCRPageResult,
    OCRPageStatus,
    OCRProviderError,
    OCRTextBlock,
    aggregate_document_status,
)
from ..preprocessing import PreprocessedDocument, PreprocessedPage

_MODEL_CACHE: dict[str, Any] = {}
_CACHE_LOCK = threading.Lock()


def _normalize_box(raw_box: Any) -> list[int]:
    if not raw_box:
        return [0, 0, 0, 0]
    try:
        if isinstance(raw_box[0], (list, tuple)):
            xs = [int(round(float(pt[0]))) for pt in raw_box]
            ys = [int(round(float(pt[1]))) for pt in raw_box]
            return [min(xs), min(ys), max(xs), max(ys)]
        if len(raw_box) >= 4:
            return [int(round(float(v))) for v in raw_box[:4]]
    except (TypeError, ValueError, IndexError):
        return [0, 0, 0, 0]
    return [0, 0, 0, 0]


class PaddleOCRProvider:
    engine_name = "paddleocr"

    def __init__(self, *, use_angle_cls: bool = True) -> None:
        self.use_angle_cls = use_angle_cls

    def is_available(self) -> bool:
        try:
            import paddleocr  # noqa: F401
            return True
        except ImportError:
            return False

    def get_versions(self) -> tuple[str, str | None]:
        try:
            pkg_ver = importlib.metadata.version("paddleocr")
        except importlib.metadata.PackageNotFoundError:
            pkg_ver = "not_installed"
        return pkg_ver, "PP-OCR-CPU"

    def _get_engine(self, language: str) -> Any:
        lang = "en" if language.lower().startswith("en") else language.lower()
        cache_key = f"{lang}:{self.use_angle_cls}"
        with _CACHE_LOCK:
            if cache_key in _MODEL_CACHE:
                return _MODEL_CACHE[cache_key]
            try:
                from paddleocr import PaddleOCR
            except ImportError as exc:
                raise OCRProviderError(
                    "ENGINE_NOT_INSTALLED",
                    "PaddleOCR package is not installed",
                    retryable=False,
                ) from exc
            try:
                os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
                engine = PaddleOCR(
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=self.use_angle_cls,
                    lang=lang,
                    ocr_version="PP-OCRv4",
                    device="cpu",
                    enable_mkldnn=False,
                )
            except (TypeError, ValueError):
                try:
                    engine = PaddleOCR(
                        use_angle_cls=self.use_angle_cls,
                        lang=lang,
                        use_gpu=False,
                        show_log=False,
                    )
                except Exception as exc:
                    raise OCRProviderError(
                        "ENGINE_INITIALIZATION_FAILED",
                        "Failed to initialize PaddleOCR CPU model",
                        retryable=False,
                    ) from exc
            except Exception as exc:
                raise OCRProviderError(
                    "ENGINE_INITIALIZATION_FAILED",
                    "Failed to initialize PaddleOCR CPU model",
                    retryable=False,
                ) from exc
            _MODEL_CACHE[cache_key] = engine
            return engine

    def _process_page(
        self,
        engine: Any,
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

        def _infer() -> Any:
            if hasattr(engine, "predict"):
                return list(engine.predict(str(page.image_path)))
            return engine.ocr(str(page.image_path), cls=self.use_angle_cls)

        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(_infer)
                raw_out = fut.result(timeout=page_timeout_seconds)
        except FuturesTimeoutError:
            return OCRPageResult(
                page_number=page.page_number,
                blocks=[],
                full_text="",
                mean_confidence=None,
                processing_time_ms=int((time.perf_counter() - t0) * 1000),
                status="failed",
                error_code="OCR_TIMEOUT",
                error_message="PaddleOCR page inference timed out",
            )
        except MemoryError:
            return OCRPageResult(
                page_number=page.page_number,
                blocks=[],
                full_text="",
                mean_confidence=None,
                processing_time_ms=int((time.perf_counter() - t0) * 1000),
                status="failed",
                error_code="OCR_OUT_OF_MEMORY",
                error_message="PaddleOCR ran out of memory on page",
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
                error_message="PaddleOCR page inference error",
            )

        parsed_blocks: list[OCRTextBlock] = []
        confs: list[float] = []
        lines_out: list[str] = []
        first_item = raw_out[0] if isinstance(raw_out, list) and raw_out else None

        # PaddleOCR 3.x dict-like OCRResult: {'rec_texts': [...], 'rec_scores': [...], 'dt_polys': [...]}
        if first_item is not None and (isinstance(first_item, dict) or hasattr(first_item, "get")):
            rec_texts = first_item.get("rec_texts") or []
            rec_scores = first_item.get("rec_scores") or []
            dt_polys = first_item.get("dt_polys") or first_item.get("rec_polys") or []
            for idx, txt_raw in enumerate(rec_texts):
                txt = str(txt_raw).strip()
                if not txt:
                    continue
                conf_val = float(rec_scores[idx]) if idx < len(rec_scores) and rec_scores[idx] is not None else None
                raw_poly = dt_polys[idx].tolist() if idx < len(dt_polys) and hasattr(dt_polys[idx], "tolist") else (dt_polys[idx] if idx < len(dt_polys) else None)
                box = _normalize_box(raw_poly)
                if conf_val is not None:
                    confs.append(conf_val)
                lines_out.append(txt)
                parsed_blocks.append(
                    OCRTextBlock(
                        text=txt,
                        confidence=round(conf_val, 4) if conf_val is not None else None,
                        bounding_box=box,
                        page_number=page.page_number,
                        reading_order=len(parsed_blocks),
                        block_type="line",
                    )
                )
        elif first_item:
            for idx, item in enumerate(first_item):
                if not isinstance(item, (list, tuple)) or len(item) < 2:
                    continue
                box = _normalize_box(item[0])
                rec = item[1]
                if isinstance(rec, (list, tuple)) and len(rec) >= 2:
                    txt = str(rec[0]).strip()
                    conf_val = float(rec[1]) if rec[1] is not None else None
                else:
                    txt = str(rec).strip()
                    conf_val = None
                if not txt:
                    continue
                if conf_val is not None:
                    confs.append(conf_val)
                lines_out.append(txt)
                parsed_blocks.append(
                    OCRTextBlock(
                        text=txt,
                        confidence=round(conf_val, 4) if conf_val is not None else None,
                        bounding_box=box,
                        page_number=page.page_number,
                        reading_order=idx,
                        block_type="line",
                    )
                )

        mean_conf = round(sum(confs) / len(confs), 4) if confs else None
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
        engine = self._get_engine(language)
        engine_ver, model_ver = self.get_versions()
        page_results = [
            self._process_page(engine, page, page_timeout_seconds=page_timeout_seconds)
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
