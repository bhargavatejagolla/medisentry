"""CLI to run MediSentry's H4 Medication Safety pipeline on train or test split."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.h4 import run_h4_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MediSentry H4 pipeline.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=BACKEND_DIR.parent / "dataset" / "new" / "H4_Medication_Safety_Checker" / "data",
    )
    parser.add_argument("--split", choices=["train", "test"], default="train")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR.parent / "submission")
    args = parser.parse_args()

    summary = run_h4_pipeline(args.data_dir, split=args.split, out_dir=args.out)
    print(summary)


if __name__ == "__main__":
    main()
