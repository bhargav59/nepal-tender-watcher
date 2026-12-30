"""Adapter for Nepal's e-GP public projects portal (bolpatra.gov.np/projects)."""

from __future__ import annotations

import hashlib
import urllib.parse

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tender_watcher.adapters.base import NoticeAdapter
from tender_watcher.models import Notice, normalize_text


class BolpatraAdapter(NoticeAdapter):
    """Extract publicly listed tender notices from the Bolpatra React SPA.

    Strictly targets ``/projects`` (allowed by bolpatra.gov.np/robots.txt).
    Never accesses disallowed ``/api``, ``/auth``, ``/dashboard``, or ``/login``.
    """

    name = "bolpatra"
    default_url = "https://bolpatra.gov.np/projects"

    def extract(self, driver: webdriver.Chrome, timeout: int = 20) -> list[Notice]:
        wait = WebDriverWait(driver, timeout)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#root")))
        # Wait until the React SPA renders meaningful content inside #root.
        wait.until(lambda d: len(normalize_text(d.find_element(By.CSS_SELECTOR, "#root").text)) > 40)

        base_url = driver.current_url
        notices: list[Notice] = []
        seen: set[str] = set()

        # First look for structured table rows (common in procurement listings).
        rows = driver.find_elements(By.CSS_SELECTOR, "table tbody tr")
        for row in rows:
            cells = [normalize_text(c.text) for c in row.find_elements(By.CSS_SELECTOR, "td")]
            cells = [c for c in cells if c]
            if len(cells) < 2:
                continue
            links = row.find_elements(By.CSS_SELECTOR, "a[href]")
            href = urllib.parse.urljoin(base_url, links[0].get_attribute("href")) if links else base_url
            title = cells[1] if len(cells[0]) <= 24 and len(cells) >= 2 else cells[0]
            notice_id = cells[0] if len(cells[0]) <= 40 else ""
            org = cells[2] if len(cells) >= 3 else ""
            deadline = cells[-1] if len(cells) >= 4 else ""
            uid_key = f"{notice_id}|{title}|{href}"
            if uid_key in seen:
                continue
            seen.add(uid_key)
            notices.append(
                Notice(
                    source=self.name,
                    notice_id=notice_id or hashlib.sha256(uid_key.encode()).hexdigest()[:16],
                    title=title,
                    url=href,
                    organization=org,
                    deadline=deadline,
                    status="listed",
                )
            )

        if notices:
            return notices

        # Fallback: extract card/link items rendered outside a <table>.
        for anchor in driver.find_elements(By.CSS_SELECTOR, "#root a[href]"):
            raw_href = (anchor.get_attribute("href") or "").strip()
            title = normalize_text(anchor.text)
            if not raw_href or not title or len(title) < 12:
                continue
            href = urllib.parse.urljoin(base_url, raw_href)
            if href in seen:
                continue
            seen.add(href)
            notices.append(
                Notice(
                    source=self.name,
                    notice_id=hashlib.sha256(f"bolpatra|{href}|{title}".encode()).hexdigest()[:16],
                    title=title,
                    url=href,
                    status="listed",
                )
            )
        return notices
