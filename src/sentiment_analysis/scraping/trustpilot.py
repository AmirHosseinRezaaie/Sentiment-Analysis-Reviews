"""Trustpilot company-review scraper for arbitrary company review URLs."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any

from src.sentiment_analysis.preprocessing.labels import normalize_rating as _parse_rating

LOGGER = logging.getLogger(__name__)


def _stable_id(name: str, date: str, stars: int | None, comment: str) -> str:
    payload = "|".join((name.strip(), date.strip(), str(stars), comment.strip()))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _text(card: Any, selectors: tuple[str, ...]) -> str:
    for selector in selectors:
        node = card.select_one(selector)
        if node:
            value = node.get_text(" ", strip=True)
            if value:
                return value
    return ""


def _rating_from_alt(alt_text: str) -> int | None:
    patterns = (
        r"rated\s+([0-9٠-٩۰-۹]+)\s+out\s+of\s+5",
        r"([0-9٠-٩۰-۹]+)\s+out\s+of\s+5\s+stars?",
        r"rated\s+([0-9٠-٩۰-۹]+)\s+stars?",
    )
    match = None
    for pattern in patterns:
        match = re.search(pattern, alt_text, re.I)
        if match:
            break
    if not match:
        return None
    return _parse_rating(match.group(1))


def parse_review_html(html: str) -> list[dict[str, Any]]:
    """Parse review cards and preserve unknown ratings as None, never zero."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(
        "[data-service-review-card-paper], [data-testid='service-review-card-v2'], "
        "article[data-review-id], [data-review-id][data-service-review-card-paper]"
    )
    reviews: list[dict[str, Any]] = []
    for card in cards:
        name = _text(card, (
            "[data-consumer-name-typography]",
            "[data-testid='consumer-name']",
            "[data-consumer-name]",
            "span[class*='typography_heading-xxs']",
            "a[href*='/users/'] span",
            ".styles_consumerInfoWrapper__6HN5O",
        ))
        date_node = card.select_one("time")
        date = (date_node.get("datetime") or date_node.get_text(" ", strip=True)) if date_node else _text(
            card, (".styles_datesWrapper__jszhG",)
        )

        stars: int | None = None
        rating_node = card.select_one("[data-service-review-rating]")
        if rating_node:
            raw_rating = rating_node.get("data-service-review-rating")
            stars = _parse_rating(raw_rating)
        if stars is None:
            for image in card.select("img[alt]"):
                stars = _rating_from_alt(image.get("alt", ""))
                if stars is not None:
                    break
        if stars is None:
            for node in card.select("[aria-label], [title]"):
                accessible_text = " ".join((node.get("aria-label") or "", node.get("title") or "")).strip()
                stars = _rating_from_alt(accessible_text)
                if stars is not None:
                    break

        comment = _text(card, (
            "p[data-service-review-text-typography]",
            "[data-service-review-text-typography]",
            "[data-testid='review-content']",
            "[data-review-content]",
            ".styles_reviewContent__tuXiN",
        ))
        if not (name or date or comment or stars is not None):
            continue
        review_id = card.get("data-review-id") or card.get("id") or _stable_id(name, date, stars, comment)
        title = _text(card, ("[data-service-review-title-typography]", "[data-testid='review-title']"))
        reviews.append({
            "id": str(review_id),
            "name": name,
            "date": date,
            "stars": stars,
            "title": title,
            "comment": comment,
        })
    return reviews


def _next_page_url(driver: Any) -> str | None:
    from selenium.webdriver.common.by import By

    links = driver.find_elements(
        By.CSS_SELECTOR,
        'a[name="pagination-button-next"][aria-label="Next page"], a[name="pagination-button-next"]',
    )
    if not links:
        return None
    link = links[0]
    if not link.is_enabled() or link.get_attribute("aria-disabled") == "true":
        return None
    href = link.get_attribute("href")
    return href or "__CLICK_NEXT__"


def _expected_review_count(page_source: str) -> int | None:
    """Read Trustpilot's visible review total when the page exposes it."""
    from bs4 import BeautifulSoup

    text = BeautifulSoup(page_source, "html.parser").get_text(" ", strip=True)
    normalized = "".join(str(int(char)) if char.isdigit() else char for char in text)
    match = re.search(r"(?:Reviews?\s+out\s+of|از\s+مجموع)\s*([\d,]+)", normalized, re.I)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _raise_if_access_blocked(page_source: str) -> None:
    """Stop cleanly when Trustpilot refuses automated access."""
    blocked_markers = (
        "identified as coming from a bot",
        "your request has been blocked",
        "access denied",
    )
    if any(marker in page_source.casefold() for marker in blocked_markers):
        raise RuntimeError(
            "Trustpilot blocked this automated request. No complete dataset was saved; "
            "any partial checkpoint remains separate. "
            "Use an approved access method or contact Trustpilot support."
        )


def _validate_rating_coverage(reviews: list[dict[str, Any]], minimum: float) -> float:
    """Reject empty or weakly rated extracts before they can replace a dataset."""
    if not reviews:
        raise RuntimeError("Trustpilot returned no review cards; existing output was preserved.")
    valid_count = sum(_parse_rating(review.get("stars")) is not None for review in reviews)
    coverage = valid_count / len(reviews)
    if coverage < minimum:
        raise RuntimeError(
            f"Trustpilot rating coverage is {coverage:.1%}; "
            f"at least {minimum:.1%} is required. Existing output was preserved."
        )
    return coverage


def scrape_reviews(
    url: str,
    *,
    output_path: str | Path | None = None,
    headless: bool = False,
    wait_seconds: int = 20,
    minimum_rating_coverage: float = 0.95,
    max_reviews: int | None = None,
) -> "pd.DataFrame":
    """Collect reviews and atomically save only a sufficiently rated dataset."""
    import pandas as pd
    from selenium.webdriver.support.ui import WebDriverWait

    from .common import (
        atomic_write_csv,
        checkpoint_path,
        create_chrome_driver,
        validate_max_reviews,
    )

    if not 0 < minimum_rating_coverage <= 1:
        raise ValueError("minimum_rating_coverage must be greater than 0 and at most 1")
    validate_max_reviews(max_reviews)
    driver = create_chrome_driver(headless=headless, wait_seconds=wait_seconds)
    destination = Path(output_path) if output_path else Path("data/trustpilot") / "reviews.csv"
    partial = checkpoint_path(destination)
    collected: dict[str, dict[str, Any]] = {}
    visited_pages: set[str] = set()
    expected_reviews: int | None = None

    try:
        driver.get(url)
        _raise_if_access_blocked(driver.page_source)
        while True:
            current_url = driver.current_url
            if current_url in visited_pages:
                raise RuntimeError("صفحه‌بندی Trustpilot به URL تکراری رسید؛ برای جلوگیری از حلقه متوقف شد.")
            visited_pages.add(current_url)

            WebDriverWait(driver, wait_seconds).until(
                lambda d: d.find_elements(
                    "css selector",
                    "[data-service-review-card-paper], [data-testid='service-review-card-v2'], article[data-review-id]",
                )
            )
            _raise_if_access_blocked(driver.page_source)
            expected_reviews = expected_reviews or _expected_review_count(driver.page_source)
            page_reviews = parse_review_html(driver.page_source)
            previous_count = len(collected)
            for review in page_reviews:
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break

            if len(collected) > previous_count:
                atomic_write_csv(pd.DataFrame(collected.values()), partial)

            LOGGER.info("Trustpilot reviews collected: %d (page %d)", len(collected), len(visited_pages))

            if max_reviews is not None and len(collected) >= max_reviews:
                break

            next_url = _next_page_url(driver)
            if next_url is None:
                if expected_reviews is not None and len(collected) < expected_reviews:
                    raise RuntimeError(
                        f"Trustpilot exposed {len(collected)} reviews but reports {expected_reviews}; "
                        "pagination ended early. Partial checkpoint preserved and final output was not replaced."
                    )
                break
            if next_url == "__CLICK_NEXT__":
                next_button = driver.find_element(
                    "css selector", 'a[name="pagination-button-next"]'
                )
                driver.execute_script("arguments[0].click();", next_button)
                WebDriverWait(driver, wait_seconds).until(lambda d: d.current_url != current_url)
            else:
                if next_url in visited_pages:
                    raise RuntimeError("لینک صفحه بعدی Trustpilot تکراری است؛ استخراج متوقف شد.")
                driver.get(next_url)

        frame = pd.DataFrame(collected.values())
        if max_reviews is not None:
            frame = frame.head(max_reviews)
        rating_coverage = _validate_rating_coverage(
            frame.to_dict(orient="records"), minimum_rating_coverage
        )

        atomic_write_csv(frame, destination)
        partial.unlink(missing_ok=True)
        LOGGER.info("Saved %d Trustpilot reviews with %.1f%% rating coverage", len(frame), rating_coverage * 100)
        return frame
    except Exception:
        if collected:
            atomic_write_csv(pd.DataFrame(collected.values()), partial)
        raise
    finally:
        driver.quit()


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Extract reviews from any Trustpilot company URL")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--minimum-rating-coverage", type=float, default=0.95)
    parser.add_argument("--max-reviews", type=int)
    args = parser.parse_args()
    url = args.url or input("لینک صفحه نظرات شرکت در Trustpilot را وارد کنید: ").strip()
    frame = scrape_reviews(
        url,
        output_path=args.output,
        headless=args.headless,
        minimum_rating_coverage=args.minimum_rating_coverage,
        max_reviews=args.max_reviews,
    )
    print(f"تعداد نظرات استخراج‌شده: {len(frame)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
