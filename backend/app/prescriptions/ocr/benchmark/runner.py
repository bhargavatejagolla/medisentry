from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil

from ..contracts import OCRProviderError
from ..preprocessing import preprocess_document_bytes
from ..quality import PreprocessingProfile
from ..registry import get_ocr_provider
from .dataset import BenchmarkDataset, load_benchmark_dataset
from .metrics import (
    character_error_rate,
    compute_calibration_summary,
    evaluate_prescription_fields,
    word_error_rate,
)


def collect_environment_info() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    pkgs = ["pillow", "opencv-python", "opencv-python-headless", "numpy", "pymupdf", "paddleocr", "paddlepaddle", "pytesseract", "psutil"]
    installed = {d.metadata["Name"].lower(): d.version for d in importlib.metadata.distributions() if d.metadata.get("Name")}
    return {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "os": platform.platform(),
        "architecture": platform.machine(),
        "python_version": sys.version.split()[0],
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "total_ram_gb": round(vm.total / (1024**3), 2),
        "available_ram_gb": round(vm.available / (1024**3), 2),
        "dependencies": {p: installed.get(p, "not_installed") for p in pkgs},
    }


def run_benchmark(
    dataset: BenchmarkDataset,
    *,
    provider_name: str,
    profile: PreprocessingProfile,
    language: str = "en",
    page_timeout_seconds: float = 30.0,
) -> dict[str, Any]:
    provider = get_ocr_provider(provider_name)
    proc = psutil.Process(os.getpid())
    baseline_rss_mb = round(proc.memory_info().rss / (1024**2), 2)
    peak_rss_mb = baseline_rss_mb

    if not provider.is_available():
        return {
            "provider": provider_name,
            "available": False,
            "profile": profile,
            "dataset_version": dataset.dataset_version,
            "sample_count": len(dataset.samples),
            "error_code": "ENGINE_NOT_INSTALLED",
            "environment": collect_environment_info(),
        }

    # Separate warm-up iteration on the first sample (excluded from measured latency).
    init_t0 = time.perf_counter()
    if dataset.samples:
        first = dataset.samples[0]
        with preprocess_document_bytes(
            first.file_path.read_bytes(),
            content_type=first.content_type,
            document_id=first.sample_id,
            profile=profile,
        ) as prep:
            provider.process_document(prep, language=language, page_timeout_seconds=page_timeout_seconds)
    init_and_warmup_ms = int((time.perf_counter() - init_t0) * 1000)
    peak_rss_mb = max(peak_rss_mb, round(proc.memory_info().rss / (1024**2), 2))

    engine_ver, model_ver = provider.get_versions()
    page_latencies_ms: list[int] = []
    cers: list[float] = []
    wers: list[float] = []
    conf_samples: list[tuple[float | None, bool]] = []

    med_hits = med_total = 0
    str_hits = str_total = 0
    dose_hits = dose_total = 0
    freq_hits = freq_total = 0
    route_hits = route_total = 0
    dur_hits = dur_total = 0
    unreadable_total = unreadable_abstained = 0
    failures = 0
    abstentions = 0
    errors_agg: dict[str, int] = {}
    by_category: dict[str, dict[str, Any]] = {}

    for sample in dataset.samples:
        t0 = time.perf_counter()
        try:
            with preprocess_document_bytes(
                sample.file_path.read_bytes(),
                content_type=sample.content_type,
                document_id=sample.sample_id,
                profile=profile,
            ) as prep:
                ocr_res = provider.process_document(
                    prep,
                    language=language,
                    page_timeout_seconds=page_timeout_seconds,
                )
        except OCRProviderError:
            failures += 1
            continue
        except Exception:
            failures += 1
            continue

        peak_rss_mb = max(peak_rss_mb, round(proc.memory_info().rss / (1024**2), 2))
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        for p in ocr_res.pages:
            page_latencies_ms.append(p.processing_time_ms)
            if p.status == "failed":
                failures += 1
            elif p.status in {"empty", "requires_review"}:
                abstentions += 1

        pred_text = "\n".join(p.full_text for p in ocr_res.pages if p.full_text)
        cer = character_error_rate(sample.reference_text, pred_text)
        wer = word_error_rate(sample.reference_text, pred_text)
        cers.append(cer)
        wers.append(wer)

        fe = evaluate_prescription_fields(sample.items, pred_text)
        med_hits += fe.med_name_hits
        med_total += fe.med_name_total
        str_hits += fe.strength_hits
        str_total += fe.strength_total
        dose_hits += fe.dose_hits
        dose_total += fe.dose_total
        freq_hits += fe.frequency_hits
        freq_total += fe.frequency_total
        route_hits += fe.route_hits
        route_total += fe.route_total
        dur_hits += fe.duration_hits
        dur_total += fe.duration_total
        unreadable_total += fe.unreadable_total
        unreadable_abstained += fe.unreadable_abstained
        for k, v in fe.errors_by_severity.items():
            errors_agg[k] = errors_agg.get(k, 0) + v

        page_confs = [p.mean_confidence for p in ocr_res.pages if p.mean_confidence is not None]
        mean_doc_conf = round(sum(page_confs) / len(page_confs), 4) if page_confs else None
        conf_samples.append((mean_doc_conf, fe.med_name_hits == fe.med_name_total))

        cat = by_category.setdefault(
            sample.category,
            {"count": 0, "cers": [], "wers": [], "med_hits": 0, "med_total": 0, "str_hits": 0, "str_total": 0, "latencies_ms": []},
        )
        cat["count"] += 1
        cat["cers"].append(cer)
        cat["wers"].append(wer)
        cat["med_hits"] += fe.med_name_hits
        cat["med_total"] += fe.med_name_total
        cat["str_hits"] += fe.strength_hits
        cat["str_total"] += fe.strength_total
        cat["latencies_ms"].append(elapsed_ms)

    avg_lat = round(statistics.mean(page_latencies_ms), 2) if page_latencies_ms else 0.0
    p95_lat = (
        round(sorted(page_latencies_ms)[min(len(page_latencies_ms) - 1, int(0.95 * len(page_latencies_ms)))], 2)
        if page_latencies_ms
        else 0.0
    )

    category_summary = {
        k: {
            "count": v["count"],
            "mean_cer": round(statistics.mean(v["cers"]), 4) if v["cers"] else None,
            "mean_wer": round(statistics.mean(v["wers"]), 4) if v["wers"] else None,
            "medication_name_accuracy": round(v["med_hits"] / v["med_total"], 4) if v["med_total"] else None,
            "strength_accuracy": round(v["str_hits"] / v["str_total"], 4) if v["str_total"] else None,
            "mean_doc_latency_ms": round(statistics.mean(v["latencies_ms"]), 2) if v["latencies_ms"] else None,
        }
        for k, v in sorted(by_category.items())
    }

    return {
        "provider": provider_name,
        "available": True,
        "engine_version": engine_ver,
        "model_version": model_ver,
        "profile": profile,
        "dataset_version": dataset.dataset_version,
        "sample_count": len(dataset.samples),
        "init_and_warmup_ms": init_and_warmup_ms,
        "baseline_rss_mb": baseline_rss_mb,
        "peak_rss_mb": peak_rss_mb,
        "mean_cer": round(statistics.mean(cers), 4) if cers else None,
        "mean_wer": round(statistics.mean(wers), 4) if wers else None,
        "medication_name_accuracy": round(med_hits / med_total, 4) if med_total else None,
        "strength_accuracy": round(str_hits / str_total, 4) if str_total else None,
        "dose_accuracy": round(dose_hits / dose_total, 4) if dose_total else None,
        "frequency_accuracy": round(freq_hits / freq_total, 4) if freq_total else None,
        "route_accuracy": round(route_hits / route_total, 4) if route_total else None,
        "duration_accuracy": round(dur_hits / dur_total, 4) if dur_total else None,
        "unreadable_abstention_rate": round(unreadable_abstained / unreadable_total, 4) if unreadable_total else None,
        "avg_page_latency_ms": avg_lat,
        "p95_page_latency_ms": p95_lat,
        "pages_per_minute": round(60000.0 / avg_lat, 2) if avg_lat > 0 else 0.0,
        "failure_count": failures,
        "abstention_count": abstentions,
        "errors_by_severity": errors_agg,
        "confidence_calibration": compute_calibration_summary(conf_samples),
        "by_category": category_summary,
        "environment": collect_environment_info(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MediSentry Phase 8.2 CPU OCR Benchmark Runner")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--provider", type=str, default="paddleocr")
    parser.add_argument("--profile", type=str, default="basic", choices=["original", "basic", "enhanced", "document_scan"])
    parser.add_argument("--split", type=str, default="validation")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    ds = load_benchmark_dataset(args.dataset, split=args.split)
    res = run_benchmark(ds, provider_name=args.provider, profile=args.profile)
    out_json = json.dumps(res, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_json, encoding="utf-8")
    else:
        print(out_json)


if __name__ == "__main__":
    main()
