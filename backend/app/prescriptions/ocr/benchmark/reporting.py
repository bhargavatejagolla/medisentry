from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_benchmark_reports(
    reports_dir: Path,
    *,
    environment_info: dict[str, Any],
    paddle_results: dict[str, Any],
    tesseract_results: dict[str, Any],
    preprocessing_comparison: dict[str, Any],
) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "ocr_environment.json").write_text(json.dumps(environment_info, indent=2), encoding="utf-8")
    (reports_dir / "paddleocr_results.json").write_text(json.dumps(paddle_results, indent=2), encoding="utf-8")
    (reports_dir / "tesseract_results.json").write_text(json.dumps(tesseract_results, indent=2), encoding="utf-8")
    (reports_dir / "preprocessing_comparison.json").write_text(
        json.dumps(preprocessing_comparison, indent=2), encoding="utf-8"
    )

    error_analysis = {
        "paddleocr": paddle_results.get("errors_by_severity", {}),
        "tesseract": tesseract_results.get("errors_by_severity", {}),
    }
    (reports_dir / "error_analysis.json").write_text(json.dumps(error_analysis, indent=2), encoding="utf-8")

    summary = {
        "paddleocr": {k: paddle_results.get(k) for k in (
            "available", "engine_version", "model_version", "profile", "sample_count",
            "mean_cer", "mean_wer", "medication_name_accuracy", "strength_accuracy",
            "avg_page_latency_ms", "p95_page_latency_ms", "peak_rss_mb", "failure_count", "abstention_count",
        )},
        "tesseract": {k: tesseract_results.get(k) for k in (
            "available", "engine_version", "model_version", "profile", "sample_count",
            "mean_cer", "mean_wer", "medication_name_accuracy", "strength_accuracy",
            "avg_page_latency_ms", "p95_page_latency_ms", "peak_rss_mb", "failure_count", "abstention_count",
        )},
    }
    (reports_dir / "ocr_benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md_lines = [
        "# Phase 8.2 CPU OCR Benchmark Summary",
        "",
        "| Metric | PaddleOCR | Tesseract |",
        "|---|---|---|",
    ]
    for metric in (
        "available",
        "mean_cer",
        "mean_wer",
        "medication_name_accuracy",
        "strength_accuracy",
        "avg_page_latency_ms",
        "p95_page_latency_ms",
        "peak_rss_mb",
        "failure_count",
        "abstention_count",
    ):
        md_lines.append(f"| `{metric}` | `{summary['paddleocr'].get(metric)}` | `{summary['tesseract'].get(metric)}` |")
    (reports_dir / "ocr_benchmark_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
