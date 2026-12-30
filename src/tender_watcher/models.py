"""Core domain models for public procurement notices and diff runs."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime


def normalize_text(value: str | None) -> str:
    """Collapse internal whitespace and trim edges for stable comparisons."""
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class Notice:
    """Normalized representation of a single public tender or notice."""

    source: str
    notice_id: str
    title: str
    url: str
    organization: str = ""
    published_date: str = ""
    deadline: str = ""
    status: str = ""
    raw_hash: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        source = normalize_text(self.source).lower()
        title = normalize_text(self.title)
        url = normalize_text(self.url)
        org = normalize_text(self.organization)
        pub = normalize_text(self.published_date)
        deadline = normalize_text(self.deadline)
        status = normalize_text(self.status)
        notice_id = normalize_text(self.notice_id)
        if not notice_id:
            # Stable fallback key based on source + canonical URL or title.
            key_material = f"{source}|{url or title}".encode()
            notice_id = hashlib.sha256(key_material).hexdigest()[:16]

        object.__setattr__(self, "source", source)
        object.__setattr__(self, "notice_id", notice_id)
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "url", url)
        object.__setattr__(self, "organization", org)
        object.__setattr__(self, "published_date", pub)
        object.__setattr__(self, "deadline", deadline)
        object.__setattr__(self, "status", status)
        if not self.raw_hash:
            payload = "|".join([title, url, org, pub, deadline, status]).encode("utf-8")
            object.__setattr__(self, "raw_hash", hashlib.sha256(payload).hexdigest())

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.notice_id}"


@dataclass
class DiffResult:
    """Outcome of diffing a fresh scrape against SQLite state."""

    source: str
    run_id: int
    fetched_count: int
    new: list[Notice] = field(default_factory=list)
    updated: list[tuple[Notice, dict[str, tuple[str, str]]]] = field(default_factory=list)
    unchanged_count: int = 0

    @property
    def changed_count(self) -> int:
        return len(self.new) + len(self.updated)
