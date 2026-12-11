"""Central entry point for collecting reviews from supported websites."""

from __future__ import annotations

import argparse
import csv
from contextlib import contextmanager
import hashlib
import importlib
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlsplit, urlunsplit


class UnsupportedWebsiteError(ValueError):
    """Raised when a URL does not belong to a supported review website."""


LOGGER = logging.getLogger("review_scraper_manager")
STATE_FIELDS = (
    "url", "website", "status", "output_path", "reviews_count",
    "reviews_fa_count", "reviews_en_count", "started_at", "finished_at", "error",
)
PERSIAN_TEXT = re.compile(r"[\u0621-\u063a\u0641-\u064a\u067e\u0686\u0698\u06a9\u06af\u06cc]")
LATIN_TEXT = re.compile(r"[A-Za-z]")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def configure_logging(log_path: str | Path, *, verbose: bool = False) -> None:
    """Configure console and rotating file logs for long-running batch jobs."""
    LOGGER.setLevel(logging.DEBUG if verbose else logging.INFO)
    for handler in LOGGER.handlers[:]:
        handler.close()
        LOGGER.removeHandler(handler)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    LOGGER.addHandler(console)
    destination = Path(log_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        destination, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    LOGGER.addHandler(file_handler)
    # Forward each scraper's pagination/count messages to the manager's live
    # console and rotating log so a tmux session shows activity within a URL.
    for target in TARGETS:
        scraper_logger = logging.getLogger(f"src.sentiment_analysis.scraping{target.module}")
        scraper_logger.setLevel(logging.DEBUG if verbose else logging.INFO)
        scraper_logger.handlers = LOGGER.handlers[:]
        scraper_logger.propagate = False


def _read_input_csv_rows(input_path: str | Path) -> list[tuple[int, str]]:
    """Read one URL per row while preserving source line numbers."""
    path = Path(input_path)
    if not path.is_file():
        raise FileNotFoundError(f"Input CSV does not exist: {path}")
    urls: list[tuple[int, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if not header or len(header) != 1 or header[0].strip().lower() != "url":
            raise ValueError("Input CSV must contain exactly one column named 'url'.")
        for line_number, row in enumerate(reader, start=2):
            if len(row) > 1:
                raise ValueError(
                    f"CSV line {line_number} contains more than one column; "
                    "put exactly one URL on each row."
                )
            value = row[0].strip() if row else ""
            if value:
                urls.append((line_number, value))
            else:
                LOGGER.warning("Ignoring empty URL at CSV line %s", line_number)
    if not urls:
        raise ValueError("Input CSV contains no URLs.")
    return urls


def read_input_csv(input_path: str | Path) -> list[str]:
    """Read one URL per row from a single-column CSV (UTF-8 BOM is supported)."""
    return [url for _, url in _read_input_csv_rows(input_path)]


@dataclass(frozen=True)
class ClassifiedInputLink:
    """A CSV URL classified by its host before any scraper is started."""

    line_number: int
    original_url: str
    normalized_url: str | None
    website: str | None
    error: str | None = None


def classify_input_csv(input_path: str | Path) -> list[ClassifiedInputLink]:
    """Detect the supported website for every URL in the input CSV.

    Site detection is independent of page-path validation, so a recognized host
    remains visible in the report even when its URL is not a supported content page.
    """
    links: list[ClassifiedInputLink] = []
    for line_number, raw_url in _read_input_csv_rows(input_path):
        website: str | None = None
        normalized_url: str | None = None
        try:
            website = detect_website(raw_url)
            normalized_url = normalize_product_url(raw_url)
            links.append(ClassifiedInputLink(line_number, raw_url, normalized_url, website))
        except ValueError as exc:
            links.append(ClassifiedInputLink(line_number, raw_url, normalized_url, website, str(exc)))
    return links


def format_classification_report(links: list[ClassifiedInputLink]) -> str:
    """Format a concise dry-run report without starting any scraper."""
    lines: list[str] = []
    counts = {target.name: 0 for target in TARGETS}
    invalid = 0
    for link in links:
        if link.error:
            invalid += 1
            site = link.website or "unsupported"
            lines.append(f"[{link.line_number}] INVALID ({site}) | {link.original_url} | {link.error}")
        else:
            counts[link.website] += 1
            lines.append(f"[{link.line_number}] {link.website.upper()} | {link.normalized_url}")
    summary = ", ".join(f"{site}={count}" for site, count in counts.items())
    lines.append(f"Classification complete | valid={len(links) - invalid} | invalid={invalid} | {summary}")
    return "\n".join(lines)


def _atomic_write_state(path: Path, rows: list[dict[str, str]]) -> None:
    """Atomically persist a JSON checkpoint, including the complete input queue."""
    path.parent.mkdir(parents=True, exist_ok=True)
    def total(field: str) -> int:
        return sum(int(row.get(field, 0) or 0) for row in rows)

    payload = {
        "version": 1,
        "updated_at": _utc_now(),
        "total": len(rows),
        "counts": {
            status: sum(row.get("status") == status for row in rows)
            for status in ("success", "failed", "processing", "interrupted", "pending")
        },
        "reviews": {
            "total": total("reviews_count"),
            "persian": total("reviews_fa_count"),
            "english": total("reviews_en_count"),
        },
        "items": rows,
    }
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def _load_state(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8-sig") as handle:
        first_character = handle.read(1)
        handle.seek(0)
        if first_character == "{":
            payload = json.load(handle)
        else:
            payload = None
    if payload is not None:
        if not isinstance(payload, dict) or payload.get("version") != 1:
            raise ValueError(f"Unsupported or invalid batch state file: {path}")
        items = payload.get("items")
        if not isinstance(items, list):
            raise ValueError(f"Batch state file has no valid items list: {path}")
        return {
            row["url"]: {field: str(row.get(field, "") or "") for field in STATE_FIELDS}
            for row in items if isinstance(row, dict) and row.get("url")
        }
    # Read older CSV checkpoints so existing batches can migrate without losing progress.
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return {
            row["url"]: {field: row.get(field, "") or "" for field in STATE_FIELDS}
            for row in reader if row.get("url")
        }


def _review_language(review: dict) -> str | None:
    """Classify review text using Unicode script counts; metadata is ignored."""
    comment = next(
        (review.get(key) for key in ("متن نظر", "comment", "review", "content", "text")
         if review.get(key) is not None),
        "",
    )
    text = str(comment).strip()
    if not text:
        return None
    persian_count = len(PERSIAN_TEXT.findall(text))
    latin_count = len(LATIN_TEXT.findall(text))
    if persian_count == 0 and latin_count == 0:
        return None
    return "fa" if persian_count >= latin_count else "en"


def _classify_language_series(texts):
    """Vectorized script-based language classification for a review column."""
    import pandas as pd

    values = texts.fillna("").astype(str)
    persian_count = values.str.count(PERSIAN_TEXT)
    latin_count = values.str.count(LATIN_TEXT)
    languages = pd.Series(None, index=values.index, dtype="object")
    languages.loc[(persian_count > 0) & (persian_count >= latin_count)] = "fa"
    languages.loc[(latin_count > 0) & (latin_count > persian_count)] = "en"
    return languages


def _atomic_write_frame(frame, path: Path) -> None:
    """Atomically replace a consolidated CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.close(descriptor)
    try:
        frame.to_csv(temporary_name, index=False, encoding="utf-8-sig")
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def _append_language_outputs(frame, *, url: str, website: str, output_dir: Path) -> tuple[int, int]:
    """Append one newly completed product without rereading the growing datasets."""
    import pandas as pd

    if frame is None or frame.empty:
        return 0, 0
    rows = frame.copy()
    rows["source_url"] = url
    rows["source_website"] = website
    comment_column = next(
        (key for key in ("متن نظر", "comment", "review", "content", "text") if key in rows),
        None,
    )
    rows["language"] = _classify_language_series(rows[comment_column]) if comment_column else None
    if "id" in rows:
        rows = rows.drop_duplicates(subset=["id"], keep="last")
    counts: dict[str, int] = {}
    for language, filename in (("fa", "reviews_fa.csv"), ("en", "reviews_en.csv")):
        selected = rows[rows["language"] == language]
        counts[language] = len(selected)
        if selected.empty:
            continue
        destination = output_dir / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        selected.to_csv(
            destination,
            mode="a" if destination.is_file() else "w",
            header=not destination.is_file(),
            index=False,
            encoding="utf-8-sig" if not destination.is_file() else "utf-8",
        )
    return counts.get("fa", 0), counts.get("en", 0)


def _rebuild_language_outputs(
    records: list[dict[str, str]], *, output_dir: Path
) -> tuple[int, int]:
    """Rebuild aggregate CSVs from completed per-URL files in one linear pass."""
    import pandas as pd

    output_dir.mkdir(parents=True, exist_ok=True)
    destinations = {"fa": output_dir / "reviews_fa.csv", "en": output_dir / "reviews_en.csv"}
    temporary_paths: dict[str, str] = {}
    counts = {"fa": 0, "en": 0}
    wrote = {"fa": False, "en": False}
    try:
        for language in destinations:
            descriptor, temporary_paths[language] = tempfile.mkstemp(
                prefix=f".{destinations[language].name}.", suffix=".tmp", dir=output_dir
            )
            os.close(descriptor)

        for record in records:
            output_path = Path(record.get("output_path", "")) if record.get("output_path") else None
            if record.get("status") != "success" or not output_path or not output_path.is_file():
                continue
            try:
                frame = pd.read_csv(output_path, encoding="utf-8-sig")
                if frame.empty:
                    continue
                frame["source_url"] = record["url"]
                frame["source_website"] = record.get("website", "")
                if "id" in frame:
                    frame = frame.drop_duplicates(subset=["id"], keep="last")
                comment_column = next(
                    (key for key in ("متن نظر", "comment", "review", "content", "text") if key in frame),
                    None,
                )
                frame["language"] = _classify_language_series(frame[comment_column]) if comment_column else None
                for language in destinations:
                    selected = frame[frame["language"] == language]
                    if selected.empty:
                        continue
                    selected.to_csv(
                        temporary_paths[language],
                        mode="a" if wrote[language] else "w",
                        header=not wrote[language],
                        index=False,
                        encoding="utf-8" if wrote[language] else "utf-8-sig",
                    )
                    wrote[language] = True
                    counts[language] += len(selected)
            except Exception:
                LOGGER.exception("Could not rebuild aggregate outputs from %s", output_path)

        for language, destination in destinations.items():
            if wrote[language]:
                os.replace(temporary_paths[language], destination)
            else:
                destination.unlink(missing_ok=True)
        return counts["fa"], counts["en"]
    finally:
        for temporary_path in temporary_paths.values():
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)


def _run_batch_locked(
    input_path: str | Path,
    *,
    output_dir: str | Path = "data/batch_reviews",
    state_path: str | Path | None = None,
    headless: bool = True,
    minimum_rating_coverage: float = 0.95,
    max_reviews: int | None = None,
    delay_seconds: float = 2.0,
    retry_failed: bool = True,
    state_checkpoint_interval: int = 100,
) -> dict[str, int]:
    """Process URLs sequentially with JSON resume state and language datasets."""
    if delay_seconds < 0:
        raise ValueError("delay_seconds cannot be negative")
    if state_checkpoint_interval < 1:
        raise ValueError("state_checkpoint_interval must be a positive integer")
    classified_links = classify_input_csv(input_path)
    destination = Path(output_dir)
    state_file = Path(state_path) if state_path else destination / "batch_state.json"
    legacy_state_file = destination / "batch_state.csv"
    if state_path is None and not state_file.exists() and legacy_state_file.is_file():
        state_file.parent.mkdir(parents=True, exist_ok=True)
        LOGGER.info("Migrating legacy CSV checkpoint %s to JSON state", legacy_state_file)
        legacy_state = _load_state(legacy_state_file)
        _atomic_write_state(state_file, list(legacy_state.values()))
    state = _load_state(state_file)

    # Keep the original input order and collapse duplicate URLs after normalization.
    unique_urls: list[ClassifiedInputLink] = []
    seen: set[str] = set()
    for link in classified_links:
        key = link.normalized_url or link.original_url.strip()
        if key not in seen:
            unique_urls.append(link)
            seen.add(key)
        if link.error:
            LOGGER.warning(
                "Input URL classification failed at line %s: %s (%s)",
                link.line_number, link.original_url, link.error,
            )

    rows: list[dict[str, str]] = []
    import pandas as pd
    for link in unique_urls:
        url = link.normalized_url or link.original_url.strip()
        previous = state.get(url, {})
        record = {field: "" for field in STATE_FIELDS}
        record.update(previous)
        record["url"] = url
        record["website"] = link.website or record.get("website", "")
        if not record.get("status") or record["status"] in {"processing", "interrupted"}:
            record["status"] = "pending"
        if record.get("status") == "success":
            previous_output = Path(record.get("output_path", ""))
            try:
                if not previous_output.is_file() or pd.read_csv(previous_output, encoding="utf-8-sig").empty:
                    raise ValueError("completed output is missing or empty")
            except Exception as exc:
                LOGGER.warning("Reprocessing %s because its saved output is invalid: %s", url, exc)
                record["status"] = "pending"
        if record.get("status") != "success" and link.normalized_url and link.website:
            expected_output = destination / default_output_path(
                link.normalized_url, link.website
            ).relative_to("data")
            if expected_output.is_file():
                try:
                    recovered_frame = pd.read_csv(expected_output, encoding="utf-8-sig")
                    if not recovered_frame.empty:
                        comment_column = next(
                            (key for key in ("متن نظر", "comment", "review", "content", "text") if key in recovered_frame),
                            None,
                        )
                        language_counts = (
                            _classify_language_series(recovered_frame[comment_column]).value_counts()
                            if comment_column else {}
                        )
                        record.update(
                            status="success",
                            output_path=str(expected_output),
                            reviews_count=str(len(recovered_frame)),
                            reviews_fa_count=str(int(language_counts.get("fa", 0))),
                            reviews_en_count=str(int(language_counts.get("en", 0))),
                            finished_at=record.get("finished_at") or _utc_now(),
                            error="",
                        )
                        LOGGER.info(
                            "RECOVERED completed output for %s | reviews=%s",
                            url, len(recovered_frame),
                        )
                except Exception:
                    LOGGER.exception("Could not recover existing output for %s", url)
        rows.append(record)

    counts = {
        "total": len(unique_urls), "success": 0, "failed": 0, "skipped": 0,
        "reviews": 0, "reviews_fa": 0, "reviews_en": 0,
    }
    LOGGER.info(
        "BATCH START | urls=%s | sites=%s | output=%s | state=%s",
        len(unique_urls),
        ", ".join(f"{site}={sum(link.website == site for link in unique_urls)}" for site in (target.name for target in TARGETS)),
        destination, state_file,
    )
    _atomic_write_state(state_file, rows)

    # Rebuild once from completed files. This also repairs a partial aggregate
    # left behind if the process was killed while appending the previous URL.
    fa_total, en_total = _rebuild_language_outputs(rows, output_dir=destination)
    LOGGER.info("AGGREGATES READY | reviews_fa=%s | reviews_en=%s", fa_total, en_total)

    for index, link in enumerate(unique_urls, start=1):
        url = link.normalized_url or link.original_url.strip()
        normalized = link.normalized_url
        record = rows[index - 1]
        previous = record
        if previous.get("status") == "success" and Path(previous.get("output_path", "")).is_file():
            counts["skipped"] += 1
            counts["reviews"] += int(previous.get("reviews_count", 0) or 0)
            LOGGER.info("[%s/%s] SKIP already completed: %s", index, len(unique_urls), url)
            continue
        if previous.get("status") == "failed" and not retry_failed:
            counts["skipped"] += 1
            LOGGER.info("[%s/%s] SKIP previous failure (--no-retry-failed): %s", index, len(unique_urls), url)
            continue

        record.update(url=url, status="processing", started_at=_utc_now(), finished_at="", error="")
        try:
            if link.error or not normalized or not link.website:
                raise ValueError(link.error or "Unsupported or invalid URL")
            website = link.website
            record["website"] = website
            output_path = default_output_path(normalized, website)
            # Keep all files for this batch together while preserving per-URL filenames.
            output_path = destination / output_path.relative_to("data")
            record["output_path"] = str(output_path)
            LOGGER.info("[%s/%s] START %s | %s", index, len(unique_urls), website, normalized)
            frame = extract_reviews(
                normalized,
                output_path=str(output_path),
                headless=headless,
                minimum_rating_coverage=minimum_rating_coverage,
                max_reviews=max_reviews,
            )
            fa_count, en_count = _append_language_outputs(
                frame, url=normalized, website=website, output_dir=destination
            )
            record.update(
                status="success",
                reviews_count=str(len(frame)),
                reviews_fa_count=str(fa_count),
                reviews_en_count=str(en_count),
                finished_at=_utc_now(),
            )
            counts["success"] += 1
            counts["reviews"] += len(frame)
            counts["reviews_fa"] += fa_count
            counts["reviews_en"] += en_count
            fa_total += fa_count
            en_total += en_count
            LOGGER.info(
                "[%s/%s] SUCCESS %s | reviews=%s (fa=%s en=%s) | output=%s",
                index, len(unique_urls), website, len(frame), fa_count, en_count, output_path,
            )
        except KeyboardInterrupt:
            record.update(status="interrupted", finished_at=_utc_now(), error="Interrupted by user")
            _atomic_write_state(state_file, rows)
            LOGGER.warning("Batch interrupted. Progress saved to %s", state_file)
            raise
        except Exception as exc:
            record.update(status="failed", finished_at=_utc_now(), error=f"{type(exc).__name__}: {exc}")
            counts["failed"] += 1
            LOGGER.exception("[%s/%s] FAILED %s", index, len(unique_urls), url)
        if index % state_checkpoint_interval == 0 or index == len(unique_urls):
            _atomic_write_state(state_file, rows)
        LOGGER.info(
            "PROGRESS | %s/%s URLs | completed=%s failed=%s skipped=%s | reviews=%s",
            index, len(unique_urls), counts["success"], counts["failed"],
            counts["skipped"], counts["reviews"],
        )
        if index < len(unique_urls) and delay_seconds:
            time.sleep(delay_seconds)

    counts["reviews_fa"] = fa_total
    counts["reviews_en"] = en_total
    LOGGER.info(
        "BATCH FINISHED | total=%s success=%s failed=%s skipped=%s | reviews=%s (fa=%s en=%s) | state=%s",
        counts["total"], counts["success"], counts["failed"], counts["skipped"],
        counts["reviews"], counts["reviews_fa"], counts["reviews_en"], state_file,
    )
    return counts


def run_batch(
    input_path: str | Path,
    *,
    output_dir: str | Path = "data/batch_reviews",
    state_path: str | Path | None = None,
    headless: bool = True,
    minimum_rating_coverage: float = 0.95,
    max_reviews: int | None = None,
    delay_seconds: float = 2.0,
    retry_failed: bool = True,
    state_checkpoint_interval: int = 100,
) -> dict[str, int]:
    """Run one batch at a time using an OS-released advisory file lock."""
    destination = Path(output_dir)
    state_file = Path(state_path) if state_path else destination / "batch_state.json"
    lock_path = state_file.with_suffix(state_file.suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _batch_file_lock(lock_path):
        return _run_batch_locked(
            input_path,
            output_dir=output_dir,
            state_path=state_path,
            headless=headless,
            minimum_rating_coverage=minimum_rating_coverage,
            max_reviews=max_reviews,
            delay_seconds=delay_seconds,
            retry_failed=retry_failed,
            state_checkpoint_interval=state_checkpoint_interval,
        )


@contextmanager
def _batch_file_lock(lock_path: Path):
    """Hold an advisory lock that the OS releases automatically after a crash."""
    handle = lock_path.open("a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError) as exc:
            raise RuntimeError(f"Another scraper batch is already running; lock: {lock_path}") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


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
        description="Extract reviews from one URL or a CSV batch of supported websites.",
    )
    parser.add_argument("url", nargs="?", help="URL of the product, book, or Trustpilot review page")
    parser.add_argument("--input-csv", help="CSV containing a required 'url' column; enables batch mode")
    parser.add_argument(
        "--classify-only", action="store_true",
        help="Detect websites in the CSV and exit without starting scrapers",
    )
    parser.add_argument("--output", help="Optional CSV output path")
    parser.add_argument("--headless", action="store_true", help="Run Chrome without a visible window")
    parser.add_argument("--show-browser", action="store_true", help="Show Chrome in batch mode (headless is the default)")
    parser.add_argument("--output-dir", default="data/batch_reviews", help="Directory for per-URL review CSV files")
    parser.add_argument("--state-file", help="Batch progress JSON (defaults to OUTPUT_DIR/batch_state.json)")
    parser.add_argument("--log-file", default="logs/review_scraper_manager.log", help="Rotating batch log file")
    parser.add_argument("--delay", type=float, default=2.0, help="Seconds to wait between URLs (default: 2)")
    parser.add_argument(
        "--state-checkpoint-interval", type=int, default=100,
        help="Save the full JSON state after this many URLs (default: 100)",
    )
    parser.add_argument("--no-retry-failed", action="store_true", help="Do not retry URLs previously marked failed")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    parser.add_argument("--minimum-rating-coverage", type=float, default=0.95)
    parser.add_argument("--max-reviews", type=int)
    args = parser.parse_args(argv)

    if args.classify_only and not args.input_csv:
        parser.error("--classify-only requires --input-csv")
    if args.input_csv:
        if args.url or args.output:
            parser.error("--input-csv cannot be combined with a positional URL or --output")
        if args.classify_only:
            try:
                links = classify_input_csv(args.input_csv)
            except Exception as exc:
                parser.exit(2, f"Could not classify input CSV: {exc}\n")
            print(format_classification_report(links))
            return 0 if all(link.error is None for link in links) else 1
        try:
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
            LOGGER.warning("Stopped by user; rerun the same command to resume.")
            return 130
        except Exception as exc:
            LOGGER.exception("Batch could not start: %s", exc)
            return 2
        return 0 if counts["failed"] == 0 else 1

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
