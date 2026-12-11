"""Basalam product-review scraper using its public, read-only review feed."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

LOGGER = logging.getLogger(__name__)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_REVIEWS_URL = "https://services.basalam.com/web/v1/review/product/{product_id}/reviews"


def _normalize(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _number(value: Any) -> int | None:
    if value is None:
        return None
    match = re.search(r"\d+", str(value).translate(_DIGITS))
    return int(match.group()) if match else None


def product_id_from_url(url: str) -> str:
    match = re.search(r"(?:/product/|/p/)(\d+)(?:/|$|\?)", unquote(url), re.I)
    if not match:
        raise ValueError("لینک باسلام باید شناسه محصول را در مسیر /product/123 یا /p/123 داشته باشد.")
    return match.group(1)


def _review_id(
    product_id: str, review: dict[str, Any] | str, date: str = "", stars: int | None = None, text: str = ""
) -> str:
    if isinstance(review, dict):
        user = review.get("user") if isinstance(review.get("user"), dict) else {}
        values = (product_id, review.get("id"), user.get("id"), review.get("createdAt"), review.get("star"), review.get("description"))
    else:  # Backward-compatible helper signature used by older integrations.
        values = (product_id, review, date, stars, text)
    payload = "|".join(_normalize(value) for value in values)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_review_payload(payload: dict[str, Any], *, product_id: str, source_url: str = "") -> list[dict[str, Any]]:
    """Normalize Basalam's public review response; replies are not independent reviews."""
    parsed: list[dict[str, Any]] = []
    for item in payload.get("reviews") or []:
        if not isinstance(item, dict):
            continue
        user = item.get("user") if isinstance(item.get("user"), dict) else {}
        star = _number(item.get("star"))
        if star is not None and not 1 <= star <= 5:
            star = None
        attachments = item.get("attachments") if isinstance(item.get("attachments"), dict) else {}
        photos = attachments.get("photos") or []
        photo_urls = [photo.get("LARGE") or photo.get("MEDIUM") or photo.get("PRIMARY") for photo in photos if isinstance(photo, dict)]
        parsed.append(
            {
                "id": _review_id(product_id, item),
                "source": "basalam",
                "source_url": source_url,
                "product_id": product_id,
                "name": _normalize(user.get("name")),
                "date": _normalize(item.get("createdAt")),
                "stars": star,
                "comment": _normalize(item.get("description")),
                "likes": _number(item.get("likeCount")) or 0,
                "dislikes": _number(item.get("dislikeCount")) or 0,
                "seller_reply": " | ".join(
                    _normalize(answer.get("description"))
                    for answer in item.get("answers") or []
                    if isinstance(answer, dict) and _normalize(answer.get("description"))
                ),
                "attachments": " | ".join(dict.fromkeys(url for url in photo_urls if url)),
            }
        )
    return parsed


def parse_review_cards(section: Any, driver: Any | None = None) -> list[dict[str, Any]]:
    """Compatibility parser for saved DOM snapshots and legacy integrations."""
    if driver is not None:
        raw_reviews = driver.execute_script(
            """
            const root = arguments[0];
            const cards = root.querySelectorAll('[data-testid*="review"], [class*="reviewCard"]');
            const read = (card, selectors) => {
              for (const selector of selectors) {
                const node = card.querySelector(selector);
                if (node?.innerText?.trim()) return node.innerText.trim();
              }
              return '';
            };
            return Array.from(cards, card => ({
              name: read(card, ['[class*="userName"]', '[data-testid*="user"]']),
              date: read(card, ['time', '[class*="date"]']),
              comment: read(card, ['[data-testid*="comment"]', '[class*="comment"]']),
              stars: card.querySelectorAll('.bs-rating__star--active').length || null
            }));
            """,
            section,
        ) or []
        output = []
        for item in raw_reviews:
            name, date, comment = (_normalize(item.get(key)) for key in ("name", "date", "comment"))
            stars = _number(item.get("stars"))
            output.append({"id": _review_id("", name, date, stars, comment), "نام کاربر": name,
                           "تاریخ": date, "امتیاز": stars, "متن نظر": comment})
        return output

    output = []
    for selector in ('div[data-testid*="review"]', '[data-testid*="review"]', '[class*="reviewCard"]'):
        cards = section.find_elements("css selector", selector)
        if cards:
            break
    else:
        cards = []
    for card in cards:
        def first_text(selectors: tuple[str, ...]) -> str:
            for candidate in selectors:
                nodes = card.find_elements("css selector", candidate)
                for node in nodes:
                    value = _normalize(node.text)
                    if value:
                        return value
            return ""
        name = first_text(("[class*='userName']", ".Rqze5j", "[data-testid*='user']"))
        date = first_text(("time", ".eN4XZm", "[class*='date']"))
        comment = first_text(("[data-testid*='comment']", ".nkJy9o", "[class*='comment']"))
        stars = len(card.find_elements("css selector", ".bs-rating__star--active")) or None
        output.append({"id": _review_id("", name, date, stars, comment), "نام کاربر": name,
                       "تاریخ": date, "امتیاز": stars, "متن نظر": comment})
    return output


def scrape_reviews(
    url: str,
    *,
    output_path: str | Path | None = None,
    headless: bool = True,
    wait_seconds: int = 20,
    max_reviews: int | None = None,
    page_size: int = 20,
) -> "pd.DataFrame":
    """Fetch every public review page with bounded requests and atomic checkpoints."""
    import pandas as pd

    from .common import atomic_write_csv, checkpoint_path, create_http_session, get_json, validate_max_reviews

    validate_max_reviews(max_reviews)
    if not 1 <= page_size <= 20:
        raise ValueError("page_size must be between 1 and 20")
    product_id = product_id_from_url(url)
    destination = Path(output_path) if output_path else Path("data/basalam/products") / f"{product_id}.csv"
    partial = checkpoint_path(destination)
    session = create_http_session(origin="https://basalam.com", referer=url)
    collected: dict[str, dict[str, Any]] = {}
    offset = 0
    try:
        while True:
            payload = get_json(session, _REVIEWS_URL.format(product_id=product_id), params={"limit": page_size, "offset": offset})
            page_reviews = parse_review_payload(payload, product_id=product_id, source_url=url)
            if not page_reviews and offset == 0:
                raise RuntimeError("Basalam returned no public reviews for this product; existing output was preserved.")
            previous = len(collected)
            for review in page_reviews:
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break
            if len(collected) > previous:
                atomic_write_csv(pd.DataFrame(collected.values()), partial)
                LOGGER.info("Basalam reviews collected: %d (offset %d)", len(collected), offset)
            if max_reviews is not None and len(collected) >= max_reviews:
                break
            if not payload.get("has_next") or not page_reviews:
                break
            next_offset = offset + len(payload.get("reviews") or [])
            if next_offset <= offset:
                raise RuntimeError("Basalam pagination did not advance; partial checkpoint preserved.")
            offset = next_offset

        frame = pd.DataFrame(list(collected.values()))
        if max_reviews is not None:
            frame = frame.head(max_reviews)
        if frame.empty:
            raise RuntimeError("Basalam returned no usable reviews; existing output was preserved.")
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
