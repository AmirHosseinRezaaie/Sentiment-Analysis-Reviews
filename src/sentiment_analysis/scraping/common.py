"""Shared browser and persistence helpers for review scrapers."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

import requests


def create_chrome_driver(*, headless: bool, wait_seconds: int) -> Any:
    """Create a lean Selenium session without loading non-essential images."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    options = Options()
    options.page_load_strategy = "eager"
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1280,1024")
    options.add_argument("--disable-background-networking")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-notifications")
    options.add_argument("--no-first-run")
    options.add_experimental_option(
        "prefs",
        {
            "profile.managed_default_content_settings.images": 2,
            "profile.default_content_setting_values.notifications": 2,
        },
    )

    configured_driver = os.environ.get("CHROMEDRIVER_PATH", "").strip()
    driver_path = configured_driver or shutil.which("chromedriver")

    try:
        if driver_path:
            from selenium.webdriver.chrome.service import Service

            driver = webdriver.Chrome(service=Service(executable_path=driver_path), options=options)
        else:
            driver = webdriver.Chrome(options=options)
    except Exception as exc:
        from selenium.common.exceptions import WebDriverException

        if isinstance(exc, WebDriverException):
            detail = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
            raise RuntimeError(
                "Could not start ChromeDriver. Set CHROMEDRIVER_PATH to an existing driver "
                "compatible with the installed Chrome browser, or put chromedriver on PATH. "
                f"Original error: {detail}"
            ) from exc
        raise
    driver.implicitly_wait(0)
    driver.set_page_load_timeout(max(wait_seconds * 2, 30))
    return driver


def validate_max_reviews(max_reviews: int | None) -> None:
    if max_reviews is not None and max_reviews < 1:
        raise ValueError("max_reviews must be a positive integer")


def create_http_session(*, origin: str, referer: str) -> requests.Session:
    """Create a conservative session for public, read-only site endpoints."""
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "fa-IR,fa;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": origin,
            "Referer": referer,
        }
    )
    return session


def get_json(
    session: requests.Session,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: tuple[float, float] = (10, 30),
    retries: int = 2,
) -> dict[str, Any]:
    """GET a public JSON endpoint with bounded retries; never bypass access controls."""
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            response = session.get(url, params=params, timeout=timeout)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < retries:
                    retry_after = response.headers.get("Retry-After", "")
                    delay = min(float(retry_after), 8.0) if retry_after.replace(".", "", 1).isdigit() else 0.75 * (2**attempt)
                    time.sleep(max(0.25, delay))
                    continue
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise RuntimeError(f"Expected a JSON object from {url}.")
            return payload
        except requests.RequestException as exc:
            if isinstance(exc, requests.HTTPError):
                status = exc.response.status_code if exc.response is not None else "unknown"
                raise RuntimeError(f"Public endpoint rejected the request (HTTP {status}): {exc}") from exc
            last_error = exc
            if attempt < retries:
                time.sleep(0.5 * (2**attempt))
                continue
            break
        except ValueError as exc:
            raise RuntimeError(f"The site returned invalid JSON from {url}.") from exc

    if last_error is not None:
        raise RuntimeError(f"Could not retrieve public review data from {url}: {last_error}") from last_error
    response.raise_for_status()
    raise RuntimeError(f"Could not retrieve public review data from {url} (HTTP {response.status_code}).")


def atomic_write_csv(frame: Any, destination: str | Path, *, encoding: str = "utf-8-sig") -> None:
    """Replace a CSV only after a complete write has succeeded."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)
    try:
        frame.to_csv(temporary_path, index=False, encoding=encoding)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def checkpoint_path(destination: str | Path) -> Path:
    path = Path(destination)
    return path.with_name(f"{path.stem}.partial{path.suffix}")
