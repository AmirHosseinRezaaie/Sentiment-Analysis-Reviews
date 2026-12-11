"""Command-line entry point for the sentiment analysis project."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from src.sentiment_analysis.scraping.manager import extract_reviews

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = {
    "basalam": ROOT / "notebooks" / "experiments" / "basalam.ipynb",
    "taaghche": ROOT / "notebooks" / "experiments" / "taaghche.ipynb",
    "trustpilot": ROOT / "notebooks" / "experiments" / "trustpilot.ipynb",
}
SCRAPERS = {
    "basalam": ROOT / "src" / "sentiment_analysis" / "scraping" / "basalam.py",
    "taaghche": ROOT / "src" / "sentiment_analysis" / "scraping" / "taaghche.py",
    "trustpilot": ROOT / "src" / "sentiment_analysis" / "scraping" / "trustpilot.py",
    "digikala": ROOT / "src" / "sentiment_analysis" / "scraping" / "digikala.py",
}


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="sentiment-project",
        description="Explore the sentiment analysis project workflows.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("overview", help="Show project modules and available workflows.")

    notebook_parser = commands.add_parser("notebook", help="Open an experiment notebook.")
    notebook_parser.add_argument("source", choices=NOTEBOOKS)

    scraper_parser = commands.add_parser("scrape", help="Run an existing website scraper.")
    scraper_parser.add_argument("source", choices=SCRAPERS)
    scraper_parser.add_argument("--output", help="Optional CSV output path")
    scraper_parser.add_argument("--headless", action="store_true", help="Run Chrome without a visible window")
    scraper_parser.add_argument("--max-reviews", type=int, help="Optional maximum number of reviews")

    url_scraper_parser = commands.add_parser(
        "scrape-url",
        help="Detect the website from a URL and run its review scraper.",
    )
    url_scraper_parser.add_argument("url", nargs="?", help="Product, book, or Trustpilot review URL")
    url_scraper_parser.add_argument("--input-csv", help="CSV containing a required 'url' column")
    url_scraper_parser.add_argument(
        "--classify-only", action="store_true",
        help="Detect the website for each CSV URL and exit without starting scrapers",
    )
    url_scraper_parser.add_argument("--output", help="Optional CSV output path")
    url_scraper_parser.add_argument("--headless", action="store_true", help="Run Chrome without a visible window")
    url_scraper_parser.add_argument("--show-browser", action="store_true", help="Show Chrome in CSV batch mode")
    url_scraper_parser.add_argument("--output-dir", default="data/batch_reviews", help="Directory for batch review CSV files")
    url_scraper_parser.add_argument("--state-file", help="Batch progress JSON path (defaults to OUTPUT_DIR/batch_state.json)")
    url_scraper_parser.add_argument("--log-file", default="logs/review_scraper_manager.log", help="Batch log file path")
    url_scraper_parser.add_argument("--delay", type=float, default=2.0, help="Delay between batch URLs in seconds")
    url_scraper_parser.add_argument(
        "--state-checkpoint-interval", type=int, default=100,
        help="Save the full JSON state after this many URLs (default: 100)",
    )
    url_scraper_parser.add_argument("--no-retry-failed", action="store_true", help="Skip URLs previously marked failed")
    url_scraper_parser.add_argument("--verbose", action="store_true", help="Enable debug batch logs")
    url_scraper_parser.add_argument("--minimum-rating-coverage", type=float, default=0.95)
    url_scraper_parser.add_argument("--max-reviews", type=int)

    args = parser.parse_args()

    if args.command == "overview":
        print("Sentiment Analysis Reviews")
        print("1. Web scraping: Basalam, Taaghche, Trustpilot, Digikala")
        print("2. NLP and preprocessing: notebooks/experiments and src/sentiment_analysis/preprocessing")
        print("3. Machine learning: TF-IDF, Naive Bayes, Logistic Regression, Linear SVM (in notebooks)")
        print("4. Artifacts: data/, models/, figures/, files/, reports/")
        print("\nOpen an experiment: python -m app.main notebook basalam")
        print("Run a scraper:       python -m app.main scrape basalam")
        print("Scrape any URL:      python -m app.main scrape-url")
        return 0

    if args.command == "notebook":
        notebook = NOTEBOOKS[args.source]
        if not notebook.is_file():
            parser.error(f"Notebook not found: {notebook}")
        return subprocess.call([sys.executable, "-m", "jupyter", "lab", str(notebook)], cwd=ROOT)

    if args.command == "scrape-url":
        if args.classify_only and not args.input_csv:
            parser.error("--classify-only requires --input-csv")
        if args.input_csv:
            if args.url or args.output:
                parser.error("--input-csv cannot be combined with a positional URL or --output")
            from src.sentiment_analysis.scraping.manager import (
                classify_input_csv,
                configure_logging,
                format_classification_report,
                run_batch,
            )

            try:
                if args.classify_only:
                    classified = classify_input_csv(args.input_csv)
                    print(format_classification_report(classified))
                    return 0 if all(link.error is None for link in classified) else 1

                configure_logging(args.log_file, verbose=args.verbose)
                counts = run_batch(
                    args.input_csv,
                    output_dir=args.output_dir,
                    state_path=args.state_file,
                    headless=not args.show_browser,
                    minimum_rating_coverage=args.minimum_rating_coverage,
                    max_reviews=args.max_reviews,
                    delay_seconds=args.delay,
                    retry_failed=not args.no_retry_failed,
                    state_checkpoint_interval=args.state_checkpoint_interval,
                )
            except KeyboardInterrupt:
                print("\nپردازش متوقف شد؛ با اجرای دوباره همین فرمان ادامه می‌یابد.")
                return 130
            except Exception as exc:
                print(f"خطا در اجرای دسته‌ای: {exc}", file=sys.stderr)
                return 2
            print(
                "پایان پردازش: "
                f"موفق={counts['success']}، ناموفق={counts['failed']}، "
                f"ردشده/تکمیل‌شده={counts['skipped']}، "
                f"کل نظرها={counts['reviews']}، فارسی={counts['reviews_fa']}، انگلیسی={counts['reviews_en']}"
            )
            return 0 if counts["failed"] == 0 else 1

        url = args.url or input("لینک صفحه موردنظر را وارد کنید: ").strip()
        try:
            website_frame = extract_reviews(
                url,
                output_path=args.output,
                headless=args.headless,
                minimum_rating_coverage=args.minimum_rating_coverage,
                max_reviews=args.max_reviews,
            )
        except Exception as exc:
            print(f"خطا در استخراج: {exc}", file=sys.stderr)
            return 2
        print(f"تعداد نظرات استخراج‌شده: {len(website_frame)}")
        from src.sentiment_analysis.scraping.manager import default_output_path

        print(f"فایل خروجی: {args.output or default_output_path(url)}")
        return 0

    script = SCRAPERS[args.source]
    if not script.is_file():
        parser.error(f"Scraper not found: {script}")
    command = [sys.executable, "-m", f"src.sentiment_analysis.scraping.{args.source}"]
    if args.output:
        command.extend(["--output", args.output])
    if args.headless:
        command.append("--headless")
    if args.max_reviews is not None:
        command.extend(["--max-reviews", str(args.max_reviews)])
    return subprocess.call(command, cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
