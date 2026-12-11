"""Benchmark batch review aggregation with deterministic synthetic CSV data."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.sentiment_analysis.scraping.manager import _rebuild_language_outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--urls", type=int, default=20, help="Number of synthetic per-URL files")
    parser.add_argument(
        "--reviews-per-url", type=int, default=1000,
        help="Number of synthetic reviews in each per-URL file",
    )
    args = parser.parse_args()
    if args.urls < 1 or args.reviews_per_url < 1:
        parser.error("--urls and --reviews-per-url must be positive integers")

    records: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory(prefix="scraper-manager-benchmark-") as temporary:
        root = Path(temporary)
        for file_index in range(args.urls):
            rows = [
                {
                    "id": f"{file_index}-{row_index}",
                    "comment": (
                        f"کیفیت عالی {row_index}"
                        if row_index % 2 == 0
                        else f"Excellent quality {row_index}"
                    ),
                }
                for row_index in range(args.reviews_per_url)
            ]
            output_path = root / f"reviews-{file_index}.csv"
            pd.DataFrame(rows).to_csv(output_path, index=False, encoding="utf-8-sig")
            records.append({
                "url": f"https://example.test/product/{file_index}",
                "website": "synthetic",
                "status": "success",
                "output_path": str(output_path),
            })

        total_reviews = args.urls * args.reviews_per_url
        started = time.perf_counter()
        persian, english = _rebuild_language_outputs(records, output_dir=root / "aggregates")
        elapsed = time.perf_counter() - started

    print(json.dumps({
        "urls": args.urls,
        "reviews": total_reviews,
        "persian_reviews": persian,
        "english_reviews": english,
        "aggregation_seconds": round(elapsed, 3),
        "reviews_per_second": round(total_reviews / elapsed) if elapsed else None,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
