"""Abstract notice adapter plus CAPTCHA/anti-bot abort guard."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod

from selenium import webdriver

from tender_watcher.models import Notice
from tender_watcher.robots import ensure_allowed

logger = logging.getLogger(__name__)

# Strong signals indicating a CAPTCHA or anti-bot gate. We abort cleanly
# rather than trying to solve or bypass any challenge.
_CAPTCHA_PATTERNS = (
    "g-recaptcha",
    "h-captcha",
    "cf-turnstile",
    "verify you are human",
    "checking your browser before accessing",
    "just a moment...",
    "altcha",
)


class CaptchaDetectedError(RuntimeError):
    """Raised when a target page presents a CAPTCHA or anti-bot challenge."""


def assert_no_captcha(driver: webdriver.Chrome, url: str) -> None:
    """Abort immediately if the rendered page appears gated by anti-bot checks."""
    page_text = (driver.title + "\n" + driver.page_source).lower()
    for pattern in _CAPTCHA_PATTERNS:
        if pattern in page_text:
            raise CaptchaDetectedError(
                f"Anti-bot or CAPTCHA gate detected ({pattern!r}) at {url}; stopping without bypass."
            )


class NoticeAdapter(ABC):
    """Base interface implemented by each public procurement notice source."""

    name: str
    default_url: str

    def __init__(self, target_url: str | None = None) -> None:
        self.target_url = target_url or self.default_url

    def fetch(
        self,
        driver: webdriver.Chrome,
        user_agent: str,
        timeout: int = 20,
        default_crawl_delay: float = 5.0,
        respect_robots: bool = True,
    ) -> list[Notice]:
        """Verify robots.txt, apply crawl delay, load page, guard CAPTCHA, and extract notices."""
        delay = default_crawl_delay
        if respect_robots:
            check = ensure_allowed(self.target_url, user_agent=user_agent, timeout=min(timeout, 15))
            if check.crawl_delay is not None:
                delay = max(delay, check.crawl_delay)
            if check.note:
                logger.info("robots.txt note for %s: %s", self.target_url, check.note)

        logger.info("Loading %s (%s)", self.target_url, self.name)
        driver.get(self.target_url)
        assert_no_captcha(driver, self.target_url)
        notices = self.extract(driver, timeout=timeout)

        # Polite post-request delay when configured (never slows localhost tests).
        if respect_robots and delay > 0 and "127.0.0.1" not in self.target_url and "localhost" not in self.target_url:
            logger.debug("Sleeping %.1fs per crawl-delay policy", delay)
            time.sleep(min(delay, 10.0))

        return notices

    @abstractmethod
    def extract(self, driver: webdriver.Chrome, timeout: int = 20) -> list[Notice]:
        """Wait for page content and return normalized :class:`Notice` objects."""
