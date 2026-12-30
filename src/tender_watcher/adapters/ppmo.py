"""Adapter for Nepal's Public Procurement Monitoring Office (ppmo.gov.np)."""

from __future__ import annotations

import hashlib
import urllib.parse

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tender_watcher.adapters.base import NoticeAdapter
from tender_watcher.models import Notice, normalize_text


class PpmoAdapter(NoticeAdapter):
    """Extract public notices and announcements from ppmo.gov.np."""

    name = "ppmo"
    default_url = "https://ppmo.gov.np/"

    def extract(self, driver: webdriver.Chrome, timeout: int = 20) -> list[Notice]:
        wait = WebDriverWait(driver, timeout)
        wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        wait.until(EC.presence_of_all_elements_located((By.CSS_SELECTOR, "a[href]")))

        seen: set[str] = set()
        notices: list[Notice] = []
        base_url = driver.current_url

        # Prefer links pointing to notice/content/detail pages or PDF documents.
        anchors = driver.find_elements(By.CSS_SELECTOR, "a[href]")
        for anchor in anchors:
            raw_href = (anchor.get_attribute("href") or "").strip()
            text = normalize_text(anchor.text or anchor.get_attribute("title"))
            if not raw_href or not text or len(text) < 12:
                continue
            href = urllib.parse.urljoin(base_url, raw_href)
            parsed = urllib.parse.urlsplit(href)
            if parsed.scheme not in {"http", "https"}:
                continue

            href_l = href.lower()
            if "/gallery/" in href_l:
                continue
            is_notice_link = any(
                token in href_l
                for token in ("/content/", "/notice", "/news", "/tender", ".pdf", "/post/")
            )
            if not is_notice_link:
                continue
            if href in seen:
                continue
            seen.add(href)

            # Try to read a nearby date snippet from the enclosing row/card.
            pub_date = ""
            try:
                parent_text = normalize_text(anchor.find_element(By.XPATH, "..").text)
                if parent_text and parent_text != text:
                    remainder = parent_text.replace(text, "").strip(" -|•")
                    if 4 <= len(remainder) <= 40:
                        pub_date = remainder
            except Exception:
                pass

            nid = hashlib.sha256(f"ppmo|{href}".encode()).hexdigest()[:16]
            notices.append(
                Notice(
                    source=self.name,
                    notice_id=nid,
                    title=text,
                    url=href,
                    organization="Public Procurement Monitoring Office (PPMO)",
                    published_date=pub_date,
                    status="published",
                )
            )

        return notices
