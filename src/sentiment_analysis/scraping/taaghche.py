"""Taaghche book-review scraper with incremental, loss-safe pagination."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)


def _normalize(value: str) -> str:
    return " ".join((value or "").split())


def _stable_id(name: str, date: str, stars: int | None, comment: str) -> str:
    payload = "|".join((_normalize(name), _normalize(date), str(stars), _normalize(comment)))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_review_html(html: str) -> list[dict[str, Any]]:
    """Parse top-level book reviews and ignore nested replies."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    blocks = soup.select("div[class*='bookComments_comment']")
    reviews: list[dict[str, Any]] = []
    for block in blocks:
        parent = block.parent
        is_reply = False
        while parent is not None and getattr(parent, "name", None):
            classes = parent.get("class", [])
            if any("bookComments_replies" in item for item in classes):
                is_reply = True
                break
            parent = parent.parent
        if is_reply:
            continue

        info = block.select_one("[class*='bookComments_info']")
        name_node = info.select_one("[class*='name'], [class*='user']") if info else None
        name = name_node.get_text(" ", strip=True) if name_node else ""
        if not name and info:
            containers = info.find_all("div")
            if len(containers) >= 2:
                inner = containers[1].find_all("div", recursive=False)
                if inner:
                    name = inner[0].get_text(" ", strip=True)

        stars: int | None = None
        if info:
            rating_node = info.select_one("[aria-label*='از'], [aria-label*='ستاره'], [title*='از']")
            if rating_node:
                import re

                import unicodedata

                raw = rating_node.get("aria-label") or rating_node.get("title") or ""
                digits = "".join(str(unicodedata.digit(char)) if char.isdigit() else char for char in raw)
                match = re.search(r"([1-5])", digits)
                if match:
                    stars = int(match.group(1))
            if stars is None:
                active = info.select(".icon-star-2")
                if active:
                    stars = min(len(active), 5)

        date_node = block.select_one("time, [class*='date']")
        date = date_node.get_text(" ", strip=True) if date_node else ""
        content_node = block.select_one("[class*='bookComments_content']")
        comment = content_node.get_text(" ", strip=True) if content_node else ""
        if not (name or date or comment or stars is not None):
            continue
        reviews.append(
            {
                "id": _stable_id(name, date, stars, comment),
                "name": _normalize(name),
                "date": _normalize(date),
                "stars": stars,
                "comment": _normalize(comment),
            }
        )
    return reviews


def _get_comments_url(driver: Any, url: str, wait_seconds: int) -> str:
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    driver.get(url)
    if "comments" in driver.current_url.lower():
        return driver.current_url

    WebDriverWait(driver, wait_seconds).until(
        lambda current: current.find_elements(By.CSS_SELECTOR, "[class*='commentBox_header']")
    )
    links = driver.find_elements(By.CSS_SELECTOR, "[class*='commentBox_headerMore'] a[href]")
    if links:
        href = links[0].get_attribute("href")
        if href:
            return href

    buttons = driver.find_elements(By.CSS_SELECTOR, "[class*='commentBox_headerMore']")
    if not buttons:
        raise RuntimeError("لینک مشاهده همه نظرات در صفحه کتاب طاقچه پیدا نشد.")
    driver.execute_script("arguments[0].click();", buttons[0])
    WebDriverWait(driver, wait_seconds).until(lambda current: current.current_url != url)
    return driver.current_url


def _load_more_button(driver: Any) -> Any | None:
    from selenium.webdriver.common.by import By

    buttons = driver.find_elements(By.CSS_SELECTOR, "button[class*='bookComments_moreButton']")
    if not buttons:
        return None
    button = buttons[0]
    if not button.is_enabled() or button.get_attribute("aria-disabled") == "true":
        return None
    return button


def _more_button_is_disabled(driver: Any) -> bool:
    from selenium.webdriver.common.by import By

    buttons = driver.find_elements(By.CSS_SELECTOR, "button[class*='bookComments_moreButton']")
    return bool(buttons) and (
        not buttons[0].is_enabled() or buttons[0].get_attribute("aria-disabled") == "true"
    )


def _visible_review_html(driver: Any) -> list[str]:
    """Fetch only top-level review cards instead of serializing the full page."""
    return driver.execute_script(
        """
        return Array.from(document.querySelectorAll('div[class*="bookComments_comment"]'))
          .filter(card => !card.parentElement?.closest('div[class*="bookComments_replies"]'))
          .map(card => card.outerHTML);
        """
    ) or []


def _visible_reviews(driver: Any) -> list[dict[str, Any]]:
    cards = _visible_review_html(driver)
    return parse_review_html("<div>" + "".join(cards) + "</div>")


def scrape_reviews(
    url: str,
    *,
    output_path: str | Path | None = None,
    headless: bool = False,
    wait_seconds: int = 12,
    max_reviews: int | None = None,
    max_stalled_pages: int = 2,
) -> "pd.DataFrame":
    """Collect all accessible review batches and preserve progress on failures."""
    import pandas as pd
    from selenium.webdriver.support.ui import WebDriverWait

    from .common import atomic_write_csv, checkpoint_path, create_chrome_driver, validate_max_reviews

    validate_max_reviews(max_reviews)
    if max_stalled_pages < 1:
        raise ValueError("max_stalled_pages must be at least 1")

    destination = Path(output_path) if output_path else Path("data/Taaghche") / "reviews.csv"
    partial = checkpoint_path(destination)
    driver = create_chrome_driver(headless=headless, wait_seconds=wait_seconds)
    collected: dict[str, dict[str, Any]] = {}

    try:
        comments_url = _get_comments_url(driver, url, wait_seconds)
        if driver.current_url != comments_url:
            driver.get(comments_url)
        WebDriverWait(driver, wait_seconds).until(
            lambda current: current.find_elements("css selector", "[class*='bookComments_comment']")
        )

        stalled_pages = 0
        while True:
            page_reviews = _visible_reviews(driver)
            previous_count = len(collected)
            for review in page_reviews:
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break

            if len(collected) > previous_count:
                atomic_write_csv(pd.DataFrame(collected.values()), partial)
                LOGGER.info("Taaghche reviews collected: %d", len(collected))
            if max_reviews is not None and len(collected) >= max_reviews:
                break

            button = _load_more_button(driver)
            if button is None:
                break

            before_count = len(_visible_review_html(driver))
            driver.execute_script("arguments[0].click();", button)
            try:
                WebDriverWait(driver, wait_seconds).until(
                    lambda current: len(_visible_review_html(current)) > before_count
                    or not current.find_elements(
                        "css selector", "button[class*='bookComments_moreButton']"
                    )
                    or _more_button_is_disabled(current)
                )
            except Exception as exc:
                if _load_more_button(driver) is None:
                    break
                raise RuntimeError(
                    "طاقچه پاسخ بارگذاری نظرات بیشتر را نداد؛ استخراج ناقص متوقف شد و checkpoint حفظ شد."
                ) from exc

            after_count = len(_visible_review_html(driver))
            if after_count <= before_count:
                if _more_button_is_disabled(driver):
                    try:
                        WebDriverWait(driver, wait_seconds).until(
                            lambda current: len(_visible_review_html(current)) > before_count
                            or not current.find_elements(
                                "css selector", "button[class*='bookComments_moreButton']"
                            )
                            or not _more_button_is_disabled(current)
                        )
                    except Exception:
                        if _more_button_is_disabled(driver):
                            break
                    after_count = len(_visible_review_html(driver))
                if after_count > before_count:
                    stalled_pages = 0
                    continue
                stalled_pages += 1
                if _load_more_button(driver) is None:
                    break
                if stalled_pages >= max_stalled_pages:
                    raise RuntimeError("صفحه‌بندی طاقچه پیشرفت نکرد؛ برای جلوگیری از خروجی ناقص متوقف شد.")
            else:
                stalled_pages = 0
                if _more_button_is_disabled(driver):
                    try:
                        WebDriverWait(driver, wait_seconds).until(
                            lambda current: _load_more_button(current) is not None
                            or not current.find_elements(
                                "css selector", "button[class*='bookComments_moreButton']"
                            )
                        )
                    except Exception:
                        if _more_button_is_disabled(driver):
                            break

        frame = pd.DataFrame(list(collected.values()))
        if max_reviews is not None:
            frame = frame.head(max_reviews)
        if frame.empty:
            raise RuntimeError("طاقچه هیچ نظری در دسترس قرار نداد؛ فایل قبلی حفظ شد.")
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

    parser = argparse.ArgumentParser(description="Extract reviews from any Taaghche book URL")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--max-reviews", type=int)
    args = parser.parse_args()
    url = args.url or input("لینک کتاب یا صفحه نظرات طاقچه را وارد کنید: ").strip()
    frame = scrape_reviews(url, output_path=args.output, headless=args.headless, max_reviews=args.max_reviews)
    print(f"تعداد نظرات استخراج‌شده: {len(frame)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
