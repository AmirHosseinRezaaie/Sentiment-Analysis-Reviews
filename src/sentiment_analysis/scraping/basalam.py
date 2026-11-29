"""Basalam product-review scraper with incremental virtual-list collection."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _review_id(name: str, date: str, stars: int | None, text: str) -> str:
    raw = "|".join((_normalize(name), _normalize(date), str(stars), _normalize(text)))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _first_text(card: Any, selectors: tuple[str, ...]) -> str:
    for selector in selectors:
        elements = card.find_elements("css selector", selector)
        for element in elements:
            value = _normalize(element.text)
            if value:
                return value
    return ""


def parse_review_cards(section: Any, driver: Any | None = None) -> list[dict[str, Any]]:
    """Parse the currently rendered cards from Basalam's virtual review list."""
    if driver is not None:
        raw_reviews = driver.execute_script(
            """
            const root = arguments[0];
            const selectors = [
              'div[data-testid*="review"]', '[data-testid*="review"]',
              'div.eN63l8._9ltxo8', '[class*="reviewCard"]'
            ];
            let cards = [];
            for (const selector of selectors) {
              cards = Array.from(root.querySelectorAll(selector));
              if (cards.length) break;
            }
            const read = (node, selectors) => {
              for (const selector of selectors) {
                const element = node.querySelector(selector);
                const value = element?.innerText?.trim();
                if (value) return value;
              }
              return '';
            };
            return cards.map(card => ({
              name: read(card, ['[class*="userName"]', '.Rqze5j', '[data-testid*="user"]']),
              date: read(card, ['time', '.eN4XZm', '[class*="date"]']),
              comment: read(card, ['[data-testid*="comment"]', '.nkJy9o', '[class*="comment"]', '[class*="reviewText"]']),
              stars: card.querySelectorAll('.bs-rating__star--active').length || null
            }));
            """,
            section,
        )
        parsed = []
        for review in raw_reviews or []:
            name = _normalize(review.get("name", ""))
            date = _normalize(review.get("date", ""))
            comment = _normalize(review.get("comment", ""))
            stars = review.get("stars")
            if not (name or date or comment or stars is not None):
                continue
            parsed.append(
                {
                    "id": _review_id(name, date, stars, comment),
                    "نام کاربر": name,
                    "تاریخ": date,
                    "امتیاز": stars,
                    "متن نظر": comment,
                }
            )
        return parsed

    from selenium.webdriver.common.by import By

    cards = []
    for selector in (
        'div[data-testid*="review"]',
        '[data-testid*="review"]',
        "div.eN63l8._9ltxo8",
        "[class*='reviewCard']",
    ):
        cards = section.find_elements(By.CSS_SELECTOR, selector)
        if cards:
            break

    parsed: list[dict[str, Any]] = []
    for card in cards:
        name = _first_text(card, ("[class*='userName']", ".Rqze5j", "[data-testid*='user']"))
        date = _first_text(card, ("time", ".eN4XZm", "[class*='date']"))
        comment = _first_text(
            card,
            ("[data-testid*='comment']", ".nkJy9o", "[class*='comment']", "[class*='reviewText']"),
        )
        active = card.find_elements(By.CSS_SELECTOR, ".bs-rating__star--active")
        stars = len(active) if active else None
        if not (name or date or comment or stars is not None):
            continue
        parsed.append(
            {
                "id": _review_id(name, date, stars, comment),
                "نام کاربر": name,
                "تاریخ": date,
                "امتیاز": stars,
                "متن نظر": comment,
            }
        )
    return parsed


def _open_review_section(driver: Any, url: str, wait_seconds: int) -> tuple[Any, Any]:
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    driver.get(url)
    button = WebDriverWait(driver, wait_seconds).until(
        lambda current: next(
            iter(
                current.find_elements(
                    By.XPATH,
                    "//button[contains(., 'تجربه خریدها') or contains(., 'نظرات')]",
                )
            ),
            False,
        )
    )
    if button is False:
        raise RuntimeError("بخش نظرات محصول باسلام پیدا نشد؛ لینک محصول را بررسی کنید.")
    driver.execute_script("arguments[0].click();", button)
    section = WebDriverWait(driver, wait_seconds).until(
        lambda current: current.find_element(By.CSS_SELECTOR, "div.bs-modal__content")
    )
    scroller = WebDriverWait(driver, wait_seconds).until(
        lambda current: section.find_element(
            By.CSS_SELECTOR,
            '[data-testid="virtuoso-scroller"], [class*="virtuoso-scroller"]',
        )
    )
    return section, scroller


def scrape_reviews(
    url: str,
    *,
    output_path: str | Path | None = None,
    headless: bool = False,
    stable_rounds: int = 4,
    wait_seconds: int = 12,
    max_reviews: int | None = None,
) -> "pd.DataFrame":
    """Collect accessible reviews, checkpoint progress, and stop on a stable end."""
    import pandas as pd
    from selenium.webdriver.support.ui import WebDriverWait

    from .common import atomic_write_csv, checkpoint_path, create_chrome_driver, validate_max_reviews

    validate_max_reviews(max_reviews)
    if stable_rounds < 2:
        raise ValueError("stable_rounds must be at least 2")

    destination = Path(output_path) if output_path else Path("data/basalam") / "reviews.csv"
    partial = checkpoint_path(destination)
    driver = create_chrome_driver(headless=headless, wait_seconds=wait_seconds)
    collected: dict[str, dict[str, Any]] = {}

    try:
        section, scroller = _open_review_section(driver, url, wait_seconds)
        unchanged_rounds = 0
        last_signature: tuple[int, int, int] | None = None

        while unchanged_rounds < stable_rounds:
            before_count = len(collected)
            for review in parse_review_cards(section, driver):
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break

            if len(collected) != before_count:
                frame = pd.DataFrame(collected.values())
                atomic_write_csv(frame, partial)
                LOGGER.info("Basalam reviews collected: %d", len(collected))

            if max_reviews is not None and len(collected) >= max_reviews:
                break

            position = driver.execute_script(
                "return [arguments[0].scrollTop, arguments[0].scrollHeight, arguments[0].clientHeight];",
                scroller,
            )
            visible_ids = {review["id"] for review in parse_review_cards(section, driver)}
            signature = (int(position[0]), int(position[1]), len(collected))
            driver.execute_script(
                "arguments[0].scrollTop = Math.min(arguments[0].scrollTop + Math.max(400, arguments[0].clientHeight * 0.85), arguments[0].scrollHeight);",
                scroller,
            )

            try:
                WebDriverWait(driver, 3).until(
                    lambda current: {review["id"] for review in parse_review_cards(section, current)}
                    != visible_ids
                    or current.execute_script(
                        "return arguments[0].scrollTop >= arguments[0].scrollHeight - arguments[0].clientHeight - 1;",
                        scroller,
                    )
                )
            except Exception:
                pass

            after = driver.execute_script(
                "return [arguments[0].scrollTop, arguments[0].scrollHeight, arguments[0].clientHeight];",
                scroller,
            )
            for review in parse_review_cards(section, driver):
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break

            after_signature = (int(after[0]), int(after[1]), len(collected))
            if after_signature == signature or after_signature == last_signature:
                unchanged_rounds += 1
            else:
                unchanged_rounds = 0
            last_signature = after_signature

        frame = pd.DataFrame(list(collected.values()))
        if max_reviews is not None:
            frame = frame.head(max_reviews)
        if frame.empty:
            raise RuntimeError("باسلام هیچ نظری در دسترس قرار نداد؛ فایل قبلی حفظ شد.")
        atomic_write_csv(frame, destination)
        partial.unlink(missing_ok=True)
        return frame
    except Exception:
        if collected:
            atomic_write_csv(pd.DataFrame(collected.values()), partial)
        raise
    finally:
        driver.quit()


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Extract reviews from a Basalam product URL")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--max-reviews", type=int)
    args = parser.parse_args()
    url = args.url or input("لینک محصول باسلام را وارد کنید: ").strip()
    frame = scrape_reviews(url, output_path=args.output, headless=args.headless, max_reviews=args.max_reviews)
    print(f"تعداد نظرات استخراج‌شده: {len(frame)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
