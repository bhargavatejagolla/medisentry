from __future__ import annotations

import hashlib
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any

import psutil
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ...extraction.service import extract_from_ocr_result
from ..preprocessing import preprocess_document_bytes
from ..quality import PreprocessingProfile
from ..registry import get_ocr_provider
from .corpus_builder import _render_rx_image
from .metrics import character_error_rate, word_error_rate


def _render_two_column_image(left_lines: list[str], right_lines: list[str]) -> Image.Image:
    img = Image.new("RGB", (1200, 720), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont = ImageFont.truetype("arial.ttf", 22)
        small_font: ImageFont.FreeTypeFont | ImageFont.ImageFont = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
        small_font = font

    draw.text((40, 32), "CHANDRAPURI CLINIC - SYNTHETIC RX", fill=(15, 15, 15), font=small_font)
    draw.text((40, 62), "Date: 2026-12-15   Rx ID: SYN-2COL", fill=(15, 15, 15), font=small_font)
    draw.line([(40, 96), (1160, 96)], fill=(15, 15, 15), width=2)
    draw.line([(600, 108), (600, 680)], fill=(80, 80, 80), width=2)

    y = 120
    for line in left_lines:
        draw.text((45, y), line, fill=(15, 15, 15), font=font)
        y += 56
    y = 120
    for line in right_lines:
        draw.text((620, y), line, fill=(15, 15, 15), font=font)
        y += 56
    return img


def _render_low_res_phone(lines: list[str], seed: int) -> Image.Image:
    img = _render_rx_image(lines, rotate_deg=1.2, blur_radius=0.3, low_contrast=True, noisy=True, seed=seed)
    small = img.resize((520, 364), Image.Resampling.BILINEAR)
    return small.resize((1000, 700), Image.Resampling.BILINEAR)


def _norm_val(v: str | None) -> str:
    if not v:
        return ""
    return " ".join(v.lower().strip().split())


def build_prescription_validation_v1(output_dir: Path) -> Path:
    """Create the versioned synthetic prescription-validation-v1 dataset with 12 clinical categories."""
    output_dir.mkdir(parents=True, exist_ok=True)
    fixtures_dir = output_dir / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    specs: list[dict[str, Any]] = [
        {
            "sample_id": "clear_printed_001",
            "category": "clear_printed",
            "fmt": "png",
            "lines": [
                "1. Tab Glycomet 500 mg - 1 tablet BD PO for 30 days",
                "2. Tab Telma 40 mg - 1 tablet OD PO for 30 days",
            ],
            "expected_items": [
                {"medication_name": "Glycomet", "strength": "500 mg", "dose": "1 tablet", "frequency": "BD", "route": "PO", "duration": "30 days"},
                {"medication_name": "Telma", "strength": "40 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "low_res_phone_001",
            "category": "low_resolution_phone",
            "fmt": "png_lowres",
            "lines": [
                "1. Cap Omez 20 mg - 1 capsule OD PO for 14 days",
                "2. Tab Atorva 10 mg - 1 tablet HS PO for 30 days",
            ],
            "expected_items": [
                {"medication_name": "Omez", "strength": "20 mg", "dose": "1 capsule", "frequency": "OD", "route": "PO", "duration": "14 days"},
                {"medication_name": "Atorva", "strength": "10 mg", "dose": "1 tablet", "frequency": "HS", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "rotated_skewed_001",
            "category": "rotated_skewed",
            "fmt": "png",
            "style": {"rotate_deg": 5.5, "blur_radius": 0.2, "noisy": True},
            "lines": [
                "1. Tab Ecosprin 75 mg - 1 tablet OD PO for 30 days",
                "2. Tab Lasix 40 mg - 1 tablet OD PO for 15 days",
            ],
            "expected_items": [
                {"medication_name": "Ecosprin", "strength": "75 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "30 days"},
                {"medication_name": "Lasix", "strength": "40 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "15 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "blurred_poor_light_001",
            "category": "blurred_poor_light",
            "fmt": "png",
            "style": {"rotate_deg": 1.0, "blur_radius": 1.3, "low_contrast": True, "noisy": True},
            "lines": [
                "1. Tab Thyronorm 50 mcg - 1 tablet OD PO for 60 days",
            ],
            "expected_items": [
                {"medication_name": "Thyronorm", "strength": "50 mcg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "60 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "multipage_pdf_001",
            "category": "multipage_pdf",
            "fmt": "pdf",
            "pages_lines": [
                ["1. Tab Glycomet 500 mg - 1 tablet BD PO for 30 days"],
                ["2. Tab Atorva 20 mg - 1 tablet HS PO for 30 days"],
            ],
            "expected_items": [
                {"medication_name": "Glycomet", "strength": "500 mg", "dose": "1 tablet", "frequency": "BD", "route": "PO", "duration": "30 days"},
                {"medication_name": "Atorva", "strength": "20 mg", "dose": "1 tablet", "frequency": "HS", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "two_column_table_001",
            "category": "two_column_table",
            "fmt": "png_2col",
            "left_lines": ["1. Tab Telma 40 mg - 1 tablet OD PO for 30 days"],
            "right_lines": ["2. Tab Ecosprin 75 mg - 1 tablet OD PO for 30 days"],
            "expected_items": [
                {"medication_name": "Telma", "strength": "40 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "30 days"},
                {"medication_name": "Ecosprin", "strength": "75 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "handwritten_noisy_001",
            "category": "handwritten_noisy",
            "fmt": "png",
            "style": {"rotate_deg": 2.0, "blur_radius": 0.9, "low_contrast": True, "noisy": True},
            "lines": [
                "1. Tab Metformin 500 mg - 1 tablet BD PO for 30 days",
            ],
            "expected_items": [
                {"medication_name": "Metformin", "strength": "500 mg", "dose": "1 tablet", "frequency": "BD", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "missing_fields_001",
            "category": "missing_fields",
            "fmt": "png",
            "lines": [
                "1. Tab Metformin - frequency unclear",
            ],
            "expected_items": [
                {"medication_name": "Metformin", "strength": "", "dose": "", "frequency": "", "route": "", "duration": ""},
            ],
            "expect_abstention": True,
        },
        {
            "sample_id": "brand_generic_ambiguity_001",
            "category": "brand_generic_ambiguity",
            "fmt": "png",
            "lines": [
                "1. Tab Glycomet 500 mg - 1 tablet BD PO for 30 days",
            ],
            "expected_items": [
                {"medication_name": "Glycomet", "strength": "500 mg", "dose": "1 tablet", "frequency": "BD", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "combination_medicine_001",
            "category": "combination_medicines",
            "fmt": "png",
            "lines": [
                "1. Tab Telma-H 40/12.5 mg - 1 tablet OD PO for 30 days",
            ],
            "expected_items": [
                {"medication_name": "Telma-H", "strength": "40/12.5 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "similar_names_forms_001",
            "category": "similar_names_strengths_forms",
            "fmt": "png",
            "lines": [
                "1. Tab Metformin ER 500 mg - 1 tablet OD PO for 30 days",
                "2. Syr Augmentin 228.5 mg/5ml - 5 ml BD PO for 5 days",
            ],
            "expected_items": [
                {"medication_name": "Metformin ER", "strength": "500 mg", "dose": "1 tablet", "frequency": "OD", "route": "PO", "duration": "30 days"},
                {"medication_name": "Augmentin", "strength": "228.5 mg/5ml", "dose": "5 ml", "frequency": "BD", "route": "PO", "duration": "5 days"},
            ],
            "expect_abstention": False,
        },
        {
            "sample_id": "conflicting_duplicate_001",
            "category": "conflicting_duplicate",
            "fmt": "png",
            "lines": [
                "1. Tab Atorva 10 mg - 1 tablet HS PO for 30 days",
                "2. Tab Atorva 20 mg - 1 tablet HS PO for 30 days",
            ],
            "expected_items": [
                {"medication_name": "Atorva", "strength": "10 mg", "dose": "1 tablet", "frequency": "HS", "route": "PO", "duration": "30 days"},
                {"medication_name": "Atorva", "strength": "20 mg", "dose": "1 tablet", "frequency": "HS", "route": "PO", "duration": "30 days"},
            ],
            "expect_abstention": False,
        },
    ]

    samples: list[dict[str, Any]] = []
    for idx, spec in enumerate(specs):
        sid = spec["sample_id"]
        fmt = spec["fmt"]
        if fmt == "pdf":
            import pymupdf

            fitz: Any = pymupdf
            rel = f"fixtures/{sid}.pdf"
            fp = output_dir / rel
            pdf = fitz.open()
            all_lines: list[str] = []
            for p_idx, p_lines in enumerate(spec["pages_lines"]):
                all_lines.extend(p_lines)
                img = _render_rx_image(p_lines, seed=300 + idx * 10 + p_idx)
                buf = fp.with_suffix(".tmp.png")
                img.save(buf, format="PNG")
                page = pdf.new_page(width=1000, height=700)
                page.insert_image(page.rect, filename=str(buf))
                buf.unlink(missing_ok=True)
            pdf.save(fp)
            pdf.close()
            content_type = "application/pdf"
            ref_text = "CHANDRAPURI CLINIC - SYNTHETIC RX\nDate: 2026-12-15 Rx ID: SYN-001\n" + "\n".join(all_lines)
        elif fmt == "png_2col":
            rel = f"fixtures/{sid}.png"
            fp = output_dir / rel
            img = _render_two_column_image(spec["left_lines"], spec["right_lines"])
            img.save(fp, format="PNG")
            content_type = "image/png"
            ref_text = "CHANDRAPURI CLINIC - SYNTHETIC RX\nDate: 2026-12-15 Rx ID: SYN-2COL\n" + "\n".join(spec["left_lines"] + spec["right_lines"])
        elif fmt == "png_lowres":
            rel = f"fixtures/{sid}.png"
            fp = output_dir / rel
            img = _render_low_res_phone(spec["lines"], seed=400 + idx)
            img.save(fp, format="PNG")
            content_type = "image/png"
            ref_text = "CHANDRAPURI CLINIC - SYNTHETIC RX\nDate: 2026-12-15 Rx ID: SYN-001\n" + "\n".join(spec["lines"])
        else:
            rel = f"fixtures/{sid}.png"
            fp = output_dir / rel
            img = _render_rx_image(spec["lines"], seed=500 + idx, **spec.get("style", {}))
            img.save(fp, format="PNG")
            content_type = "image/png"
            ref_text = "CHANDRAPURI CLINIC - SYNTHETIC RX\nDate: 2026-12-15 Rx ID: SYN-001\n" + "\n".join(spec["lines"])

        samples.append(
            {
                "sample_id": sid,
                "category": spec["category"],
                "relative_path": rel,
                "content_type": content_type,
                "sha256_hex": hashlib.sha256(fp.read_bytes()).hexdigest(),
                "reference_text": ref_text,
                "expected_items": spec["expected_items"],
                "expect_abstention": spec["expect_abstention"],
            }
        )

    manifest = {
        "dataset_version": "prescription-validation-v1",
        "description": "Versioned synthetic non-PHI prescription benchmark across 12 clinical & image-quality categories.",
        "samples": samples,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path


def evaluate_validation_v1(
    manifest_path: Path,
    *,
    provider_name: str = "paddleocr",
    profiles: tuple[PreprocessingProfile, ...] = ("basic", "enhanced"),
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_dir = manifest_path.parent
    provider = get_ocr_provider(provider_name)
    proc = psutil.Process(os.getpid())

    results: dict[str, Any] = {"dataset_version": manifest["dataset_version"], "provider": provider_name, "profiles": {}}
    if not provider.is_available():
        results["available"] = False
        return results
    results["available"] = True

    for profile in profiles:
        cers: list[float] = []
        wers: list[float] = []
        latencies_ms: list[float] = []
        peak_rss_mb = proc.memory_info().rss / (1024**2)
        failures = 0

        field_names = ("medication_name", "strength", "dose", "frequency", "route", "duration")
        field_correct = {f: 0 for f in field_names}
        field_total = {f: 0 for f in field_names}
        expected_rows_total = 0
        detected_rows_matched = 0
        abstention_cases = 0
        abstention_correct = 0
        per_sample: list[dict[str, Any]] = []

        for sample in manifest["samples"]:
            fp = base_dir / sample["relative_path"]
            t0 = time.perf_counter()
            try:
                with preprocess_document_bytes(
                    fp.read_bytes(),
                    content_type=sample["content_type"],
                    document_id=sample["sample_id"],
                    profile=profile,
                ) as prep:
                    ocr_res = provider.process_document(prep)
                    pages_meta = {p.page_number: p for p in prep.pages}
                    ext = extract_from_ocr_result(ocr_res, pages_meta=pages_meta)
            except Exception as exc:
                failures += 1
                per_sample.append({"sample_id": sample["sample_id"], "category": sample["category"], "error": type(exc).__name__})
                continue

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)
            peak_rss_mb = max(peak_rss_mb, proc.memory_info().rss / (1024**2))

            hyp_text = "\n".join(p.full_text for p in ocr_res.pages)
            cer = character_error_rate(sample["reference_text"], hyp_text)
            wer = word_error_rate(sample["reference_text"], hyp_text)
            cers.append(cer)
            wers.append(wer)

            exp_items = sample["expected_items"]
            expected_rows_total += len(exp_items)
            detected_rows_matched += min(len(ext.medication_rows), len(exp_items))

            def _field_val(row: Any, fname: str) -> str:
                ef = row.fields.get(fname)
                if ef is None or ef.status in ("missing", "unreadable"):
                    return ""
                return _norm_val(ef.normalized_value or ef.raw_text)

            if sample["expect_abstention"]:
                abstention_cases += 1
                # Abstention means missing fields stay None/empty rather than hallucinated.
                if ext.medication_rows:
                    m0 = ext.medication_rows[0]
                    if not _field_val(m0, "strength") and not _field_val(m0, "frequency") and not _field_val(m0, "duration"):
                        abstention_correct += 1
            else:
                for idx_item, exp in enumerate(exp_items):
                    pred = ext.medication_rows[idx_item] if idx_item < len(ext.medication_rows) else None
                    for fname in field_names:
                        if not exp[fname]:
                            continue
                        field_total[fname] += 1
                        if pred is not None:
                            pred_val = _field_val(pred, fname)
                            exp_val = _norm_val(exp[fname])
                            # Normalize PO / Oral equivalence for route metric
                            if fname == "route" and pred_val in ("oral", "po") and exp_val in ("oral", "po"):
                                field_correct[fname] += 1
                            elif exp_val in pred_val or pred_val == exp_val:
                                field_correct[fname] += 1

            per_sample.append(
                {
                    "sample_id": sample["sample_id"],
                    "category": sample["category"],
                    "cer": round(cer, 4),
                    "wer": round(wer, 4),
                    "latency_ms": round(elapsed_ms, 1),
                    "expected_rows": len(exp_items),
                    "detected_rows": len(ext.medication_rows),
                }
            )

        results["profiles"][profile] = {
            "sample_count": len(manifest["samples"]),
            "failures": failures,
            "mean_cer": round(statistics.mean(cers), 4) if cers else None,
            "mean_wer": round(statistics.mean(wers), 4) if wers else None,
            "mean_latency_ms": round(statistics.mean(latencies_ms), 1) if latencies_ms else None,
            "p95_latency_ms": round(sorted(latencies_ms)[max(0, int(0.95 * len(latencies_ms)) - 1)], 1) if latencies_ms else None,
            "peak_rss_mb": round(peak_rss_mb, 1),
            "row_detection_recall": round(detected_rows_matched / expected_rows_total, 4) if expected_rows_total else 0.0,
            "abstention_accuracy": round(abstention_correct / abstention_cases, 4) if abstention_cases else 1.0,
            "field_accuracy": {
                fname: round(field_correct[fname] / field_total[fname], 4) if field_total[fname] else None
                for fname in field_names
            },
            "per_sample": per_sample,
        }

    return results
