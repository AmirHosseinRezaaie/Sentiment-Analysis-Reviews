"""Digikala product-review scraper with dynamic, loss-safe review loading."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

LOGGER = logging.getLogger(__name__)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _normalize(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _number(value: Any) -> int | None:
    if value is None:
        return None
    digits = str(value).translate(_DIGITS)
    match = re.search(r"-?\d[\d,٬،]*", digits)
    if not match:
        return None
    try:
        return int(re.sub(r"[,٬،]", "", match.group()))
    except ValueError:
        return None


def product_id_from_url(url: str) -> str:
    """Return the DKP identifier from a Digikala product URL."""
    match = re.search(r"(?:^|/)dkp-(\d+)(?:/|$)", unquote(url).split("?", 1)[0], re.I)
    if not match:
        raise ValueError("لینک دیجی‌کالا باید شامل شناسه محصول با الگوی dkp-123 باشد.")
    return match.group(1)


def _stable_id(product_id: str, name: str, date: str, stars: int | None, comment: str) -> str:
    payload = "|".join(map(_normalize, (product_id, name, date, stars, comment)))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_review_payload(payload: dict[str, Any], *, product_id: str, source_url: str = "") -> list[dict[str, Any]]:
    """Normalize Digikala's public comments API response."""
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    parsed: list[dict[str, Any]] = []
    for item in data.get("comments") or []:
        if not isinstance(item, dict):
            continue
        user_data = item.get("user") if isinstance(item.get("user"), dict) else {}
        user = item.get("user_name") or user_data.get("name") or ""
        date = item.get("created_at") or item.get("createdAt") or item.get("relative_date") or ""
        comment = item.get("body") or item.get("comment") or item.get("description") or ""
        stars = _number(item.get("rate", item.get("stars")))
        if stars is not None and not 1 <= stars <= 5:
            stars = None
        purchased = item.get("purchased_item") if isinstance(item.get("purchased_item"), dict) else {}
        seller = purchased.get("seller") if isinstance(purchased.get("seller"), dict) else {}
        reactions = item.get("reactions") if isinstance(item.get("reactions"), dict) else {}
        attachments = []
        for file_item in item.get("files") or []:
            if isinstance(file_item, dict):
                urls = file_item.get("url") or []
                attachments.extend(urls if isinstance(urls, list) else [urls])
        advantages = item.get("advantages") or []
        disadvantages = item.get("disadvantages") or []
        pros = [
            (x.get("title") or x.get("text") or str(x)) if isinstance(x, dict) else str(x)
            for x in advantages if x
        ]
        cons = [
            (x.get("title") or x.get("text") or str(x)) if isinstance(x, dict) else str(x)
            for x in disadvantages if x
        ]
        parsed.append({
            "id": str(item.get("id") or _stable_id(product_id, user, date, stars, comment)),
            "source": "digikala",
            "source_url": source_url,
            "product_id": product_id,
            "name": _normalize(user),
            "date": _normalize(date),
            "stars": stars,
            "comment": _normalize(comment),
            "is_verified_buyer": bool(item.get("is_buyer", item.get("is_verified_buyer", False))),
            "seller": _normalize(seller.get("title")),
            "variant": _normalize((purchased.get("color") or {}).get("title")) if isinstance(purchased.get("color"), dict) else "",
            "likes": _number(reactions.get("likes", item.get("likes"))),
            "dislikes": _number(reactions.get("dislikes", item.get("dislikes"))),
            "pros": " | ".join(dict.fromkeys(map(_normalize, pros))),
            "cons": " | ".join(dict.fromkeys(map(_normalize, cons))),
            "attachments": " | ".join(dict.fromkeys(map(_normalize, attachments))),
        })
    return parsed


def parse_review_html(html: str, *, product_id: str = "") -> list[dict[str, Any]]:
    """Parse visible Digikala review cards; unknown ratings remain None."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    authors = soup.select("p.text-body1-strong-compact, p[class*='truncate'][class*='overflow-hidden']")
    cards = []
    seen_nodes: set[int] = set()
    for author in authors:
        card = author.find_parent("div", class_=lambda value: value and "items-start" in value and "w-full" in value and "mt-1" in value)
        if card is not None and id(card) not in seen_nodes:
            seen_nodes.add(id(card))
            cards.append(card)

    reviews: list[dict[str, Any]] = []
    for card in cards:
        name_node = card.select_one("p.text-body1-strong-compact, p[class*='truncate'][class*='overflow-hidden']")
        name = _normalize(name_node.get_text(" ", strip=True) if name_node else "")
        date_node = card.select_one("div.text-caption.whitespace-nowrap, time")
        date = _normalize(
            (date_node.get("datetime") or date_node.get_text(" ", strip=True)) if date_node else ""
        )
        buyer = any("خریدار" in _normalize(node.get_text(" ", strip=True)) for node in card.select("[class*='Badge']"))

        stars: int | None = None
        rating_nodes = card.select("[data-rating], [data-stars], [aria-label], [title]")
        for node in rating_nodes:
            explicit = _number(node.get("data-rating") or node.get("data-stars"))
            if explicit is not None and 1 <= explicit <= 5:
                stars = explicit
                break
            raw = " ".join((
                str(node.get("data-rating", "")),
                str(node.get("data-stars", "")),
                str(node.get("aria-label", "")),
                str(node.get("title", "")),
            ))
            match = re.search(
                r"(?:^|\D)([1-5])(?:\s*(?:از\s*5|/\s*5|ستاره))",
                raw.translate(_DIGITS),
            )
            if match:
                stars = int(match.group(1))
                break

        comment_node = card.select_one("p.text-body-1, p[class*='text-body-1']")
        comment = _normalize(comment_node.get_text(" ", strip=True) if comment_node else "")
        if not (name or date or comment):
            continue

        # Seller and variant details are rendered outside the review text card
        # in some Digikala layouts; do not infer them from adjacent card text.
        seller = ""
        variant = ""

        likes = dislikes = None
        for button in card.select("button[aria-label]"):
            label = _normalize(button.get("aria-label", ""))
            count = _number(button.get_text(" ", strip=True))
            if "مفید بود" in label:
                likes = count
            elif "مفید نبود" in label:
                dislikes = count

        attachments = [
            item.get("src") or item.get("href")
            for item in card.select("img[src], video[src], a[href]")
            if item.get("src") or item.get("href")
        ]
        pros = [
            _normalize(node.get_text(" ", strip=True))
            for node in card.select("[class*='positive'], [data-testid*='positive']")
            if _normalize(node.get_text(" ", strip=True))
        ]
        cons = [
            _normalize(node.get_text(" ", strip=True))
            for node in card.select("[class*='negative'], [data-testid*='negative']")
            if _normalize(node.get_text(" ", strip=True))
        ]
        reviews.append({
            "id": _stable_id(product_id, name, date, stars, comment),
            "source": "digikala",
            "product_id": product_id,
            "name": name,
            "date": date,
            "stars": stars,
            "comment": comment,
            "is_verified_buyer": buyer,
            "seller": seller,
            "variant": variant,
            "likes": likes,
            "dislikes": dislikes,
            "pros": " | ".join(dict.fromkeys(pros)),
            "cons": " | ".join(dict.fromkeys(cons)),
            "attachments": " | ".join(dict.fromkeys(attachments)),
        })
    return reviews


def _visible_review_html(driver: Any) -> list[str]:
    return driver.execute_script("""
      const authors = Array.from(document.querySelectorAll("p.text-body1-strong-compact, p[class*='truncate'][class*='overflow-hidden']"));
      const cards = new Set();
      for (const author of authors) {
        const card = author.closest("div.flex.items-start.w-full.mt-1");
        if (card) cards.add(card);
      }
      return Array.from(cards, card => card.outerHTML);
    """) or []


def _visible_reviews(driver: Any, product_id: str) -> list[dict[str, Any]]:
    return parse_review_html("<div>" + "".join(_visible_review_html(driver)) + "</div>", product_id=product_id)


def _expected_review_count(driver: Any) -> int | None:
    raw = driver.execute_script("""
      const body = document.body?.innerText || '';
      const marker = body.match(/مرتب\\s*سازی\\s*[:：][\\s\\S]{0,400}?([0-9۰-۹٠-٩][0-9۰-۹٠-٩,٬،]*)\\s*دیدگاه/);
      return marker ? marker[1] : null;
    """)
    return _number(raw)


def _expand_review_texts(driver: Any) -> None:
    driver.execute_script("""
      const roots = Array.from(document.querySelectorAll("div.flex.items-start.w-full.mt-1"));
      for (const root of roots) {
        for (const button of root.querySelectorAll('button, a')) {
          const label = (button.innerText || '').trim();
          if (label === 'ادامه' || label === 'مشاهده بیشتر') button.click();
        }
      }
    """)


def _more_button_elements(driver: Any) -> list[Any]:
    from selenium.webdriver.common.by import By

    return driver.find_elements(
        By.XPATH,
        "//button[contains(normalize-space(.), 'دیدگاه دیگر') or contains(normalize-space(.), 'دیدگاه بیشتر')]",
    )


def _load_more_button(driver: Any) -> Any | None:
    buttons = _more_button_elements(driver)
    for button in buttons:
        if button.is_enabled() and button.get_attribute("aria-disabled") != "true":
            return button
    return None


def scrape_reviews(
    url: str,
    *,
    output_path: str | Path | None = None,
    headless: bool = False,
    wait_seconds: int = 20,
    max_reviews: int | None = None,
) -> "pd.DataFrame":
    """Collect every accessible review batch and save checkpoints on failure."""
    import pandas as pd
    from .common import atomic_write_csv, checkpoint_path, create_http_session, get_json, validate_max_reviews

    validate_max_reviews(max_reviews)
    product_id = product_id_from_url(url)
    destination = Path(output_path) if output_path else Path("data/digikala/products") / f"dkp-{product_id}.csv"
    partial = checkpoint_path(destination)
    session = create_http_session(origin="https://www.digikala.com", referer=url)
    collected: dict[str, dict[str, Any]] = {}
    try:
        page = 1
        while True:
            payload = get_json(session, f"https://api.digikala.com/v1/product/{product_id}/comments/", params={"page": page})
            data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
            page_reviews = parse_review_payload(payload, product_id=product_id, source_url=url)
            if not page_reviews and page == 1:
                raise RuntimeError("Digikala returned no public comments; existing output was preserved.")
            before = len(collected)
            for review in page_reviews:
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break
            if len(collected) > before:
                atomic_write_csv(pd.DataFrame(collected.values()), partial)
                LOGGER.info("Digikala reviews collected: %d (page %d)", len(collected), page)
            if max_reviews is not None and len(collected) >= max_reviews:
                break
            pager = data.get("pager") if isinstance(data.get("pager"), dict) else {}
            total_pages = _number(pager.get("total_pages"))
            current_page = _number(pager.get("current_page")) or page
            if not page_reviews or (total_pages is not None and current_page >= total_pages):
                break
            if current_page < page:
                raise RuntimeError("Digikala pagination returned an invalid page number; partial checkpoint preserved.")
            page = current_page + 1

        frame = pd.DataFrame(list(collected.values()))
        if max_reviews is not None:
            frame = frame.head(max_reviews)
        if frame.empty:
            raise RuntimeError("هیچ دیدگاهی از دیجی‌کالا استخراج نشد؛ فایل خروجی قبلی حفظ شد.")
        atomic_write_csv(frame, destination)
        partial.unlink(missing_ok=True)
        LOGGER.info("Saved %d Digikala reviews for DKP-%s", len(frame), product_id)
        return frame
    except Exception:
        if collected:
            atomic_write_csv(pd.DataFrame(collected.values()), partial)
        raise
    finally:
        session.close()


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Extract all accessible reviews from a Digikala product")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--max-reviews", type=int)
    args = parser.parse_args()
    url = args.url or input("لینک محصول دیجی‌کالا را وارد کنید: ").strip()
    frame = scrape_reviews(url, output_path=args.output, headless=args.headless, max_reviews=args.max_reviews)
    print(f"تعداد دیدگاه‌های استخراج‌شده: {len(frame)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
