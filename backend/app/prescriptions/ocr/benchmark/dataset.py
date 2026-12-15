from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class BenchmarkSample:
    sample_id: str
    split: str
    category: str
    source_group_id: str
    file_path: Path
    content_type: str
    sha256_hex: str
    reference_text: str
    items: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class BenchmarkDataset:
    dataset_version: str
    samples: list[BenchmarkSample]


def load_benchmark_dataset(
    dataset_dir: Path,
    *,
    split: str | None = None,
    verify_hashes: bool = True,
) -> BenchmarkDataset:
    manifest_path = dataset_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Benchmark manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = str(manifest.get("dataset_version", "1.0"))
    raw_samples = manifest.get("samples", [])

    # Enforce zero source_group_id leakage across splits.
    group_splits: dict[str, set[str]] = {}
    for entry in raw_samples:
        gid = str(entry["source_group_id"])
        group_splits.setdefault(gid, set()).add(str(entry["split"]))
    leaking = [gid for gid, splits in group_splits.items() if len(splits) > 1]
    if leaking:
        raise ValueError(f"Dataset split leakage detected for source_group_id(s): {leaking[:5]}")

    samples: list[BenchmarkSample] = []
    for entry in raw_samples:
        if split and entry["split"] != split:
            continue
        fp = dataset_dir / entry["relative_path"]
        if not fp.exists():
            raise FileNotFoundError(f"Benchmark fixture missing: {fp}")
        expected_hash = str(entry["sha256_hex"])
        if verify_hashes:
            actual_hash = hashlib.sha256(fp.read_bytes()).hexdigest()
            if actual_hash != expected_hash:
                raise ValueError(f"SHA-256 mismatch for fixture {entry['sample_id']}")
        samples.append(
            BenchmarkSample(
                sample_id=str(entry["sample_id"]),
                split=str(entry["split"]),
                category=str(entry["category"]),
                source_group_id=str(entry["source_group_id"]),
                file_path=fp,
                content_type=str(entry["content_type"]),
                sha256_hex=expected_hash,
                reference_text=str(entry["reference_text"]),
                items=list(entry.get("items", [])),
            )
        )
    return BenchmarkDataset(dataset_version=version, samples=samples)
