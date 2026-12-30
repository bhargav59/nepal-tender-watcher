"""Deterministic HTML fixture adapter used in automated Selenium E2E tests and CI."""

from __future__ import annotations

import urllib.parse

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tender_watcher.adapters.base import NoticeAdapter
from tender_watcher.models import Notice, normalize_text


class FixtureAdapter(NoticeAdapter):
    """Parse structured public notice rows rendered by the bundled fixture page."""

    name = "fixture"
    default_url = "http://127.0.0.1:8000/notices.html"

    def extract(self, driver: webdriver.Chrome, timeout: int = 20) -> list[Notice]:
        wait = WebDriverWait(driver, timeout)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table#notices tbody tr")))
        base_url = driver.current_url

        notices: list[Notice] = []
        for row in driver.find_elements(By.CSS_SELECTOR, "table#notices tbody tr"):
            notice_id = normalize_text(row.get_attribute("data-id"))
            title_el = row.find_element(By.CSS_SELECTOR, "td.title a")
            title = normalize_text(title_el.text)
            href = urllib.parse.urljoin(base_url, title_el.get_attribute("href") or "")
            org = normalize_text(row.find_element(By.CSS_SELECTOR, "td.org").text)
            pub_date = normalize_text(row.find_element(By.CSS_SELECTOR, "td.published").text)
            deadline = normalize_text(row.find_element(By.CSS_SELECTOR, "td.deadline").text)
            status = normalize_text(row.find_element(By.CSS_SELECTOR, "td.status").text)
            notices.append(
                Notice(
                    source=self.name,
                    notice_id=notice_id,
                    title=title,
                    url=href,
                    organization=org,
                    published_date=pub_date,
                    deadline=deadline,
                    status=status,
                )
            )
        return notices
