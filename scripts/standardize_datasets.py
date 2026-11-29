"""Build standardized, training-ready and quarantined review CSV files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.sentiment_analysis.preprocessing.standardize import standardize_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Standardize review datasets and isolate invalid rows")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/standardized"))
    parser.add_argument("--include-synthetic", action="store_true")
    args = parser.parse_args(argv)

    paths = sorted(
        path for path in args.data_dir.rglob("*.csv")
        if "quarantine" not in path.parts
        and "standardized" not in path.parts
        and not path.name.endswith("_scraper_export.csv")
        and ("mock" in path.parts or path.name.startswith(("raw_reviews", "comments")))
        and (args.include_synthetic or "mock" not in path.parts)
    )
    if not paths:
        parser.error(f"No eligible raw CSV files found under {args.data_dir}")

    standardized = standardize_files(paths)
    usable = standardized[standardized["is_usable_for_training"]].copy()
    quarantine = standardized[~standardized["is_usable_for_training"]].copy()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    outputs = {
        "standardized_reviews.csv": standardized,
        "training_reviews.csv": usable,
        "quarantine_reviews.csv": quarantine,
    }
    for filename, frame in outputs.items():
        frame.to_csv(args.output_dir / filename, index=False, encoding="utf-8-sig")

    report = {
        "input_files": [path.as_posix() for path in paths],
        "input_rows": len(standardized),
        "training_rows": len(usable),
        "quarantined_rows": len(quarantine),
        "synthetic_rows": int(standardized["is_synthetic"].sum()),
        "duplicate_rows": int(standardized["is_duplicate"].sum()),
        "rating_distribution": {
            str(key): int(value) for key, value in standardized["stars"].value_counts(dropna=False).items()
        },
        "sentiment_distribution_training": {
            str(key): int(value) for key, value in usable["sentiment"].value_counts(dropna=False).items()
        },
    }
    (args.output_dir / "standardization_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Standardized {len(standardized)} rows: {len(usable)} training-ready, "
        f"{len(quarantine)} quarantined; {report['synthetic_rows']} synthetic."
    )
    print(f"Outputs: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
