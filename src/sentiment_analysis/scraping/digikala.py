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
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    from .common import atomic_write_csv, checkpoint_path, create_chrome_driver, validate_max_reviews

    validate_max_reviews(max_reviews)
    product_id = product_id_from_url(url)
    destination = Path(output_path) if output_path else Path("data/digikala/products") / f"dkp-{product_id}.csv"
    partial = checkpoint_path(destination)
    driver = create_chrome_driver(headless=headless, wait_seconds=wait_seconds)
    collected: dict[str, dict[str, Any]] = {}
    try:
        driver.get(url)
        WebDriverWait(driver, wait_seconds).until(
            lambda current: current.find_elements(By.CSS_SELECTOR, "h1[data-testid='pdp-title']")
        )
        nav_items = driver.find_elements(By.CSS_SELECTOR, "li[data-cro-id='pdp-scroll-menu']")
        review_tab = next((item for item in nav_items if "دیدگاه" in item.text), None)
        if review_tab is None:
            raise RuntimeError("تب دیدگاه‌های محصول دیجی‌کالا پیدا نشد؛ ساختار صفحه تغییر کرده است.")
        driver.execute_script("arguments[0].click();", review_tab)
        WebDriverWait(driver, wait_seconds).until(
            lambda current: current.find_elements(By.XPATH, "//*[contains(normalize-space(.), 'مرتب سازی')]")
            and _visible_review_html(current)
        )
        expected_reviews = _expected_review_count(driver)

        stable_rounds = 0
        while True:
            _expand_review_texts(driver)
            page_reviews = _visible_reviews(driver, product_id)
            before = len(collected)
            for review in page_reviews:
                review["source_url"] = url
                collected.setdefault(review["id"], review)
                if max_reviews is not None and len(collected) >= max_reviews:
                    break
            if len(collected) > before:
                atomic_write_csv(pd.DataFrame(collected.values()), partial)
                LOGGER.info("Digikala reviews collected: %d", len(collected))
            if max_reviews is not None and len(collected) >= max_reviews:
                break

            button = _load_more_button(driver)
            if button is None:
                if max_reviews is None and expected_reviews is not None and len(collected) < expected_reviews:
                    raise RuntimeError(
                        f"دیجی‌کالا فقط {len(collected)} دیدگاه از {expected_reviews} دیدگاه اعلام‌شده را در DOM قرار داد "
                        "و کنترل بارگذاری بیشتری در دسترس نیست؛ فایل نهایی جایگزین نشد و checkpoint حفظ شد."
                    )
                break
            previous_cards = len(_visible_review_html(driver))
            driver.execute_script("arguments[0].click();", button)
            try:
                WebDriverWait(driver, wait_seconds).until(
                    lambda current: len(_visible_review_html(current)) > previous_cards
                    or not _more_button_elements(current)
                    or any(
                        not item.is_enabled() or item.get_attribute("aria-disabled") == "true"
                        for item in _more_button_elements(current)
                    )
                )
                if len(_visible_review_html(driver)) <= previous_cards and _more_button_elements(driver):
                    WebDriverWait(driver, wait_seconds).until(
                        lambda current: len(_visible_review_html(current)) > previous_cards
                        or not _more_button_elements(current)
                    )
            except Exception as exc:
                raise RuntimeError(
                    "دیجی‌کالا بارگذاری دیدگاه‌های بیشتر را کامل نکرد؛ checkpoint حفظ شد و خروجی نهایی جایگزین نشد."
                ) from exc
            current_cards = len(_visible_review_html(driver))
            if current_cards <= previous_cards:
                if (
                    max_reviews is None
                    and expected_reviews is not None
                    and len(collected) < expected_reviews
                    and not _more_button_elements(driver)
                ):
                    try:
                        WebDriverWait(driver, wait_seconds).until(
                            lambda current: len(_visible_review_html(current)) > previous_cards
                            or bool(_more_button_elements(current))
                        )
                    except Exception as exc:
                        raise RuntimeError(
                            f"بارگذاری متوقف شد؛ {len(collected)} دیدگاه از {expected_reviews} مورد جمع‌آوری شد. "
                            "checkpoint حفظ شد و فایل نهایی تغییر نکرد."
                        ) from exc
                stable_rounds += 1
                if _load_more_button(driver) is None:
                    break
                if stable_rounds >= 2:
                    raise RuntimeError("فهرست دیدگاه‌های دیجی‌کالا پیشرفت نکرد؛ استخراج ناقص متوقف شد.")
            else:
                stable_rounds = 0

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
        driver.quit()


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
