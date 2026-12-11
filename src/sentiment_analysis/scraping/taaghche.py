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


def book_id_from_url(url: str) -> str:
    import re
    from urllib.parse import unquote

    match = re.search(r"/(?:book|audiobook)/(\d+)(?:/|$|\?)", unquote(url), re.I)
    if not match:
        raise ValueError("لینک طاقچه باید شناسه کتاب را در مسیر /book/123 یا /audiobook/123 داشته باشد.")
    return match.group(1)


def parse_review_payload(payload: dict[str, Any], *, source_url: str = "") -> list[dict[str, Any]]:
    """Normalize Taaghche's public comments response."""
    parsed: list[dict[str, Any]] = []
    for item in payload.get("commentsList") or []:
        if not isinstance(item, dict):
            continue
        raw_rating = item.get("rate")
        try:
            rating = int(float(raw_rating)) if raw_rating is not None else None
        except (TypeError, ValueError):
            rating = None
        if rating is not None and not 1 <= rating <= 5:
            rating = None
        comment_id = item.get("id")
        name = _normalize(item.get("nickname"))
        date = _normalize(item.get("creationDate"))
        body = _normalize(item.get("comment"))
        identity = str(comment_id) if comment_id is not None else _stable_id(name, date, rating, body)
        replies = item.get("latestReplies") or []
        parsed.append({
            "id": identity,
            "source": "taaghche",
            "source_url": source_url,
            "book_id": str(item.get("bookId") or ""),
            "name": name,
            "date": date,
            "stars": rating,
            "comment": body,
            "likes": item.get("likeCount") or 0,
            "dislikes": item.get("dislikeCount") or 0,
            "recommendation": item.get("recommendation"),
            "replies_count": item.get("repliesCount") or 0,
            "replies": " | ".join(_normalize(reply.get("comment") or reply.get("text")) for reply in replies if isinstance(reply, dict)),
        })
    return parsed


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
    page_size: int = 40,
) -> "pd.DataFrame":
    """Collect all accessible review batches and preserve progress on failures."""
    import pandas as pd
    from .common import atomic_write_csv, checkpoint_path, create_http_session, get_json, validate_max_reviews

    validate_max_reviews(max_reviews)
    if max_stalled_pages < 1:
        raise ValueError("max_stalled_pages must be at least 1")
    if not 1 <= page_size <= 40:
        raise ValueError("page_size must be between 1 and 40")

    book_id = book_id_from_url(url)
    destination = Path(output_path) if output_path else Path("data/taaghche/books") / f"{book_id}.csv"
    partial = checkpoint_path(destination)
    session = create_http_session(origin="https://taaghche.com", referer=url)
    collected: dict[str, dict[str, Any]] = {}

    try:
        offset = 0
        total: int | None = None
        while True:
            payload = get_json(
                session,
                f"https://get.taaghche.com/v2/book/{book_id}/comments",
                params={"trackingData": 110160240, "start": offset, "size": page_size},
            )
            page_reviews = parse_review_payload(payload, source_url=url)
            if not page_reviews:
                if offset == 0:
                    raise RuntimeError("Taaghche returned no public reviews; existing output was preserved.")
                break
            total = payload.get("total") if isinstance(payload.get("total"), int) else total
            previous = len(collected)
            for review in page_reviews:
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break
            if len(collected) > previous:
                atomic_write_csv(pd.DataFrame(collected.values()), partial)
                LOGGER.info("Taaghche reviews collected: %d (offset %d / total %s)", len(collected), offset, total)
            if max_reviews is not None and len(collected) >= max_reviews:
                break
            if total is not None and offset + len(page_reviews) >= total:
                break
            if len(page_reviews) < page_size:
                break
            offset += len(page_reviews)
            if offset <= 0:
                raise RuntimeError("Taaghche pagination did not advance; partial checkpoint preserved.")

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
        session.close()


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
