"""Selenium 4 Chrome driver factory with failure diagnostics."""

from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

logger = logging.getLogger(__name__)


def build_chrome_options(headless: bool = True, user_agent: str | None = None) -> Options:
    options = Options()
    # Wait for DOMContentLoaded rather than blocking on slow third-party assets.
    options.page_load_strategy = "eager"
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disk-cache-size=0")
    options.add_argument("--window-size=1440,900")
    options.add_argument("--disable-notifications")
    if user_agent:
        options.add_argument(f"--user-agent={user_agent}")
    # Capture console errors when inspecting failures.
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    return options


def capture_failure_artifacts(driver: webdriver.Chrome, out_dir: Path, prefix: str = "error") -> dict[str, Path]:
    """Save screenshot, HTML snapshot, and browser console log on failure."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    saved: dict[str, Path] = {}

    png_path = out_dir / f"{prefix}_{stamp}.png"
    try:
        driver.save_screenshot(str(png_path))
        saved["screenshot"] = png_path
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to save screenshot: %s", str(exc).splitlines()[0])

    html_path = out_dir / f"{prefix}_{stamp}.html"
    try:
        html_path.write_text(driver.page_source, encoding="utf-8")
        saved["html"] = html_path
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to save HTML snapshot: %s", str(exc).splitlines()[0])

    log_path = out_dir / f"{prefix}_{stamp}.console.log"
    try:
        entries = driver.get_log("browser")
        lines = [f"{e.get('level')} {e.get('message')}" for e in entries]
        log_path.write_text("\n".join(lines), encoding="utf-8")
        saved["console_log"] = log_path
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to capture browser console log: %s", str(exc).splitlines()[0])

    return saved


@contextmanager
def chrome_driver(
    headless: bool = True,
    user_agent: str | None = None,
    page_load_timeout: int = 30,
) -> Generator[webdriver.Chrome, None, None]:
    """Context manager yielding a managed Selenium 4 Chrome WebDriver."""
    driver = webdriver.Chrome(options=build_chrome_options(headless=headless, user_agent=user_agent))
    driver.set_page_load_timeout(page_load_timeout)
    try:
        yield driver
    finally:
        driver.quit()
