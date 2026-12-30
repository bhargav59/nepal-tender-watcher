"""Adapter for Nepal's e-GP public projects portal (bolpatra.gov.np/projects)."""

from __future__ import annotations

import hashlib
import urllib.parse

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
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
        # Wait for the SPA's async data fetch to render table rows rather than stopping
        # as soon as the navigation shell hydrates.
        try:
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table tbody tr")))
        except TimeoutException:
            wait.until(lambda d: len(normalize_text(d.find_element(By.CSS_SELECTOR, "#root").text)) > 40)

        base_url = driver.current_url
        notices: list[Notice] = []
        seen: set[str] = set()

        # Live Bolpatra /projects table layout:
        #   col 0: IFB No.
        #   col 1: Project / public entity (title, IFB, entity, "Published", BS date, AD date)
        #   col 2: Deadline NST (BS date, AD date, days left)
        #   col 3: Status
        rows = driver.find_elements(By.CSS_SELECTOR, "table tbody tr")
        for row in rows:
            tds = row.find_elements(By.CSS_SELECTOR, "td")
            if len(tds) < 2:
                continue
            links = row.find_elements(By.CSS_SELECTOR, "a[href]")
            href = urllib.parse.urljoin(base_url, links[0].get_attribute("href")) if links else base_url
            raw_id = normalize_text(tds[0].text)
            proj_lines = [normalize_text(line) for line in tds[1].text.splitlines() if normalize_text(line)]

            title = proj_lines[0] if proj_lines else raw_id
            organization = ""
            published_date = ""
            if len(proj_lines) >= 3:
                # Skip repeated IFB line when present.
                org_idx = 2 if proj_lines[1] == raw_id else 1
                if org_idx < len(proj_lines) and proj_lines[org_idx].lower() != "published":
                    organization = proj_lines[org_idx]
            for line in proj_lines:
                if "AD" in line and not published_date:
                    published_date = line

            deadline_lines = (
                [normalize_text(line) for line in tds[2].text.splitlines() if normalize_text(line)]
                if len(tds) >= 3
                else []
            )
            deadline = ""
            for line in deadline_lines:
                if "AD" in line:
                    deadline = line
                    break
            if not deadline and deadline_lines:
                deadline = " | ".join(deadline_lines[:2])

            status = normalize_text(tds[3].text) if len(tds) >= 4 else "listed"
            notice_id = raw_id or hashlib.sha256(f"{title}|{href}".encode()).hexdigest()[:16]
            uid_key = f"{notice_id}|{href}"
            if uid_key in seen:
                continue
            seen.add(uid_key)
            notices.append(
                Notice(
                    source=self.name,
                    notice_id=notice_id,
                    title=title,
                    url=href,
                    organization=organization,
                    published_date=published_date,
                    deadline=deadline,
                    status=status,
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
