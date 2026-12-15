from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pymupdf as fitz
import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.prescriptions.ocr import (
    OCRPageResult,
    OCRProviderError,
    get_ocr_provider,
    list_registered_providers,
    preprocess_document_bytes,
)
from app.prescriptions.ocr.benchmark.dataset import load_benchmark_dataset
from app.prescriptions.ocr.benchmark.metrics import (
    character_error_rate,
    evaluate_prescription_fields,
    word_error_rate,
)
from app.prescriptions.ocr.contracts import aggregate_document_status
from app.prescriptions.ocr.providers.tesseract import TesseractOCRProvider


def _make_png_bytes(width: int = 800, height: int = 600, *, blank: bool = False, text: str = "Tab Glycomet 500 mg") -> bytes:
    img = Image.new("RGB", (width, height), (255, 255, 255))
    if not blank:
        draw = ImageDraw.Draw(img)
        draw.text((40, 40), text, fill=(10, 10, 10))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes(*, text_page: bool = True, image_page: bool = False, rotate: int = 0) -> bytes:
    doc = fitz.open()
    if text_page:
        p1 = doc.new_page(width=595, height=842)
        p1.insert_text((72, 72), "Tab Metformin 500 mg BD")
        if rotate:
            p1.set_rotation(rotate)
    if image_page:
        p2 = doc.new_page(width=595, height=842)
        png = _make_png_bytes(600, 400, text="Tab Atorva 10 mg HS")
        p2.insert_image(p2.rect, stream=png)
    out = doc.tobytes()
    doc.close()
    return out


def test_preprocess_image_profiles_and_cleanup() -> None:
    png = _make_png_bytes(900, 700)
    temp_path: Path | None = None
    for profile in ("original", "basic", "enhanced", "document_scan"):
        with preprocess_document_bytes(png, content_type="image/png", document_id="doc-1", profile=profile) as prep:
            temp_path = prep.temp_dir
            assert prep.page_count == 1
            page = prep.pages[0]
            assert page.status == "completed"
            assert page.image_path is not None and page.image_path.exists()
            assert page.quality.is_blank is False
        assert not temp_path.exists()


def test_preprocess_blank_and_corrupt_documents() -> None:
    blank_png = _make_png_bytes(800, 600, blank=True)
    with preprocess_document_bytes(blank_png, content_type="image/png") as prep:
        assert prep.pages[0].quality.is_blank is True
        assert prep.pages[0].quality.quality_status == "unusable"

    with pytest.raises(ValueError, match="CORRUPT_DOCUMENT"):
        preprocess_document_bytes(b"not-a-pdf", content_type="application/pdf")


def test_preprocess_mixed_and_rotated_pdf() -> None:
    pdf = _make_pdf_bytes(text_page=True, image_page=True, rotate=90)
    with preprocess_document_bytes(pdf, content_type="application/pdf", skip_text_layer_render=True) as prep:
        assert prep.page_count == 2
        assert prep.pages[0].source_type == "pdf_text"
        assert prep.pages[0].status == "skipped_text_layer"
        assert "Metformin" in (prep.pages[0].extracted_text_layer or "")
        assert prep.pages[0].quality.rotation_detected == 90
        assert prep.pages[1].source_type == "pdf_rendered"
        assert prep.pages[1].status == "completed"


def test_preprocess_clamps_excessive_dimensions() -> None:
    # 6000 x 5000 = 30M pixels > 25M limit
    huge_img = Image.new("RGB", (6000, 5000), (255, 255, 255))
    buf = io.BytesIO()
    huge_img.save(buf, format="PNG")
    with preprocess_document_bytes(buf.getvalue(), content_type="image/png") as prep:
        p = prep.pages[0]
        assert p.width * p.height <= 25_000_000


def test_registry_and_unavailable_provider_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    providers = list_registered_providers()
    assert "paddleocr" in providers
    assert "tesseract" in providers

    with pytest.raises(OCRProviderError) as exc_unknown:
        get_ocr_provider("nonexistent_engine")
    assert exc_unknown.value.code == "OCR_PROVIDER_ERROR"

    monkeypatch.setattr("app.prescriptions.ocr.providers.tesseract._resolve_tesseract_bin", lambda: None)
    tess = TesseractOCRProvider()
    assert tess.is_available() is False
    png = _make_png_bytes()
    with preprocess_document_bytes(png, content_type="image/png") as prep:
        with pytest.raises(OCRProviderError) as exc_tess:
            tess.process_document(prep)
        assert exc_tess.value.code == "ENGINE_NOT_INSTALLED"


def test_aggregate_document_status_partial_failure() -> None:
    p1 = OCRPageResult(page_number=1, blocks=[], full_text="ok", mean_confidence=None, processing_time_ms=10, status="completed")
    p2 = OCRPageResult(page_number=2, blocks=[], full_text="", mean_confidence=None, processing_time_ms=5, status="failed", error_code="OCR_TIMEOUT")
    assert aggregate_document_status([p1, p2]) == "partial_failure"
    assert aggregate_document_status([p2]) == "failed"


def test_benchmark_metrics_and_leakage_guard(tmp_path: Path) -> None:
    assert character_error_rate("Glycomet 500 mg", "Glycomet 500 mg") == 0.0
    assert word_error_rate("Tab Glycomet 500 mg", "Tab Glycomet 500") == 0.25

    items = [
        {"medication_name": "Glycomet", "strength": "2.5 mg", "dose": "1 tablet", "frequency": "BD"},
        {"medication_name": "SecretUnreadable", "medication_name_state": "unreadable"},
    ]
    fe = evaluate_prescription_fields(items, "Tab Glycomet 25 mg 1 tablet BD")
    assert fe.med_name_hits == 1
    assert fe.strength_hits == 0
    assert fe.errors_by_severity["decimal_point_loss"] == 1
    assert fe.unreadable_abstained == 1

    # Verify dataset split leakage check
    f1 = tmp_path / "a.png"
    f1.write_bytes(_make_png_bytes())
    h1 = hashlib.sha256(f1.read_bytes()).hexdigest()
    manifest = {
        "dataset_version": "1.0",
        "samples": [
            {"sample_id": "s1", "split": "development", "category": "clean", "source_group_id": "g1", "relative_path": "a.png", "content_type": "image/png", "sha256_hex": h1, "reference_text": "x"},
            {"sample_id": "s2", "split": "validation", "category": "clean", "source_group_id": "g1", "relative_path": "a.png", "content_type": "image/png", "sha256_hex": h1, "reference_text": "x"},
        ],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="split leakage"):
        load_benchmark_dataset(tmp_path)
