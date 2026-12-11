"""Central entry point for collecting reviews from supported websites."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlsplit, urlunsplit


class UnsupportedWebsiteError(ValueError):
    """Raised when a URL does not belong to a supported review website."""


@dataclass(frozen=True)
class ScraperTarget:
    name: str
    domains: tuple[str, ...]
    module: str


TARGETS = (
    ScraperTarget("basalam", ("basalam.com",), ".basalam"),
    ScraperTarget("taaghche", ("taaghche.com",), ".taaghche"),
    ScraperTarget("trustpilot", ("trustpilot.com",), ".trustpilot"),
    ScraperTarget("digikala", ("digikala.com",), ".digikala"),
)


def detect_website(url: str) -> str:
    """Return the scraper key for a supported URL, rejecting lookalike hosts."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("آدرس صفحه خالی است.")

    candidate = url.strip()
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("آدرس واردشده معتبر نیست؛ یک URL با http یا https وارد کنید.")
    if parsed.username or parsed.password:
        raise ValueError("آدرس نباید شامل نام کاربری یا گذرواژه باشد.")

    host = parsed.hostname.lower().rstrip(".")
    for target in TARGETS:
        if any(host == domain or host.endswith(f".{domain}") for domain in target.domains):
            return target.name
    supported = ", ".join(domain for target in TARGETS for domain in target.domains)
    raise UnsupportedWebsiteError(f"این سایت پشتیبانی نمی‌شود. دامنه‌های پشتیبانی‌شده: {supported}")


def normalize_product_url(url: str) -> str:
    """Normalize a supported product/review URL and reject non-content pages."""
    candidate = url.strip() if isinstance(url, str) else ""
    if not candidate:
        raise ValueError("آدرس صفحه خالی است.")
    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlsplit(candidate)
    website = detect_website(candidate)
    path_parts = [unquote(part).strip() for part in parsed.path.split("/") if part.strip()]

    if website == "trustpilot" and (len(path_parts) < 2 or path_parts[0].casefold() != "review"):
        raise ValueError("Trustpilot در این پروژه صفحه نظرات شرکت با الگوی /review/ را می‌پذیرد، نه لینک محصول فروشگاهی.")
    if website == "digikala" and not re.search(r"(?:^|/)dkp-\d+(?:/|$)", unquote(parsed.path), re.I):
        raise ValueError("لینک دیجی‌کالا باید صفحه محصول با شناسه dkp- داشته باشد.")
    if not path_parts:
        raise ValueError("لینک صفحه اصلی سایت است؛ لینک مستقیم محصول یا صفحه نظرات را وارد کنید.")

    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/") or "/", parsed.query, ""))


def default_output_path(url: str, website: str | None = None) -> Path:
    """Create a deterministic per-product output path to avoid overwriting datasets."""
    normalized_url = normalize_product_url(url)
    website = website or detect_website(normalized_url)
    parsed = urlsplit(normalized_url)
    meaningful_parts = [part for part in unquote(parsed.path).split("/") if part]
    slug = re.sub(r"[^\w-]+", "-", meaningful_parts[-1], flags=re.UNICODE).strip("-_")
    slug = (slug or website)[:48].lower()
    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:10]
    collection = "companies" if website == "trustpilot" else "products"
    return Path("data") / website / collection / f"{slug}-{digest}.csv"


def extract_reviews(
    url: str,
    *,
    output_path: str | None = None,
    headless: bool = False,
    minimum_rating_coverage: float = 0.95,
    max_reviews: int | None = None,
):
    """Dispatch a URL to its site-specific scraper and return its DataFrame.

    Scrapers continue until the website reports that no further reviews exist,
    unless the caller supplies an explicit maximum review count.
    """
    url = normalize_product_url(url)
    website = detect_website(url)
    if max_reviews is not None and max_reviews < 1:
        raise ValueError("max_reviews باید عددی بزرگ‌تر از صفر باشد.")
    if not 0 < minimum_rating_coverage <= 1:
        raise ValueError("minimum_rating_coverage باید بزرگ‌تر از صفر و حداکثر ۱ باشد.")
    target = next(item for item in TARGETS if item.name == website)
    module = importlib.import_module(target.module, package=__package__)
    scraper: Callable = getattr(module, "scrape_reviews")
    options = {
        "output_path": output_path or default_output_path(url, website),
        "headless": headless,
        "max_reviews": max_reviews,
    }
    if website == "trustpilot":
        options["minimum_rating_coverage"] = minimum_rating_coverage
    return scraper(url, **options)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="review-scraper",
        description="Extract reviews from a Basalam, Taaghche, Trustpilot, or Digikala page.",
    )
    parser.add_argument("url", nargs="?", help="URL of the product, book, or Trustpilot review page")
    parser.add_argument("--output", help="Optional CSV output path")
    parser.add_argument("--headless", action="store_true", help="Run Chrome without a visible window")
    parser.add_argument("--minimum-rating-coverage", type=float, default=0.95)
    parser.add_argument("--max-reviews", type=int)
    args = parser.parse_args(argv)

    url = args.url or input("لینک محصول یا صفحه نظرات را وارد کنید: ").strip()
    try:
        website = detect_website(url)
        print(f"سایت شناسایی‌شده: {website}")
        frame = extract_reviews(
            url,
            output_path=args.output,
            headless=args.headless,
            minimum_rating_coverage=args.minimum_rating_coverage,
            max_reviews=args.max_reviews,
        )
    except Exception as exc:
        parser.exit(2, f"خطا در استخراج: {exc}\n")

    print(f"استخراج پایان یافت؛ تعداد نظرات دریافت‌شده: {len(frame)}")
    print(f"فایل خروجی: {args.output or default_output_path(url)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
